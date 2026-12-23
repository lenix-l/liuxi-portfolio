# 电商订单系统（后端）

基于 Spring Boot + MyBatis-Plus 的订单核心链路实现：订单状态机、事务一致性、Redis SETNX 幂等支付回调、乐观锁库存扣减，以及 JUnit 5 参数化单元测试与 GitHub Actions 流水线。

## 设计取舍

- **订单状态机**：`OrderStateMachine` 用迁移表集中约束「待支付 → 已支付 → 已发货 → 已完成 / 已取消」，Service 层不再散落 `if (status == ...)`。
- **事务边界**：状态流转与库存回写放在同一事务（`TransactionTemplate`）内；库存扣减因需要「乐观锁失败重试」，放在事务外执行，每次重试都能读到最新 `version`，避免 RR 隔离级别下快照读让重试失效；落单失败时补偿回补库存。
- **支付回调幂等**：Redis `SETNX`（`pay:callback:{orderNo}:{tradeNo}`，TTL 24h）防重；处理异常时释放幂等键，允许渠道重试；已支付订单收到重复通知直接返回当前状态。
- **库存扣减**：`UPDATE product SET stock = stock - ? , version = version + 1 WHERE id = ? AND version = ? AND stock >= ?`，失败重试 3 次，库存不足直接 409。
- **刻意不引入**分布式锁、消息队列与微服务组件：单机部署、日订单千级以内的规模，以上方案足够且更容易保证正确性。

## 目录结构

```
02-ecommerce-order-system/backend/
├── pom.xml
└── src/main/java/com/liuxi/order/
    ├── controller/OrderController.java
    ├── service/OrderService.java, StockService.java
    ├── statemachine/OrderStateMachine.java
    ├── mapper/OrderMapper.java, ProductMapper.java, OrderLogMapper.java
    ├── domain/OrderStatus.java, OrderAction.java, entity/
    ├── dto/  common/
└── src/test/java/com/liuxi/order/
    ├── statemachine/OrderStateMachineTest.java
    └── service/OrderServiceTest.java, StockServiceTest.java
```

## 快速开始

```bash
# 1. 初始化数据库
mysql -uroot -p < src/main/resources/schema.sql
# 2. 启动 MySQL 与 Redis 后运行
mvn spring-boot:run
```

配置项：`MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DB`、`MYSQL_USER`、`MYSQL_PASSWORD`、`REDIS_HOST`、`REDIS_PORT`、`app.order.stock-retry-times`、`app.order.pay-idempotent-hours`。

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/orders` | 创建订单 `{userId, productId, quantity}` |
| POST | `/api/orders/pay-callback` | 支付回调 `{orderNo, tradeNo}`（幂等） |
| POST | `/api/orders/{orderNo}/cancel` | 取消订单并回补库存 |
| POST | `/api/orders/{orderNo}/ship` | 发货 |
| POST | `/api/orders/{orderNo}/confirm` | 确认收货 |
| GET | `/api/orders/{orderNo}` | 订单详情 |

```bash
curl -s -X POST http://localhost:8081/api/orders -H "Content-Type: application/json" \
  -d '{"userId":1,"productId":1,"quantity":2}'
# 重复调用同一个 tradeNo，只有第一次会迁移为 PAID
curl -s -X POST http://localhost:8081/api/orders/pay-callback -H "Content-Type: application/json" \
  -d '{"orderNo":"O2026...","tradeNo":"T001"}'
```

## 状态机

```
PENDING_PAY(待支付) --PAY--> PAID(已支付) --SHIP--> SHIPPED(已发货) --CONFIRM--> COMPLETED(已完成)
PENDING_PAY(待支付) --CANCEL--> CANCELLED(已取消)   # 同时回补库存
```

## 测试

```bash
mvn test
```

- `OrderStateMachineTest`：4 条合法迁移 + 13 条非法迁移（参数化）
- `StockServiceTest`：版本冲突重试成功、3 次失败抛 409、库存不足拒绝、商品不存在 404
- `OrderServiceTest`：建单扣库存落单、扣减失败不落单、落单异常补偿回补、支付回调首次迁移、重复回调幂等、异常释放幂等键、取消回补库存、已支付不可取消、发货与确认收货

## 与简历口径的对应说明

- 500 并发下单超卖为 0、200 次重复回调无重复扣减：由乐观锁条件更新（`stock >= quantity`）与 `SETNX` 幂等键在机制上保证；仓库未内置压测报告，压测数据请以自己环境用 JMeter / wrk 实测为准。
- 「取消订单未释放库存」的回归用例已覆盖在 `OrderServiceTest#cancelReleasesStock` 与 `#cancelRejectedAfterPaid`。

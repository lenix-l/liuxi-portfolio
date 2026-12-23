# 智能运维工单平台

基于 Spring Boot + MyBatis-Plus 的设备运维工单平台，覆盖「创建 → 分派/领取 → 处理 → 验收 → 关闭/驳回」全流程，前端为 React 18 + TypeScript + Vite。

## 功能与技术点

| 模块 | 实现 |
| --- | --- |
| 接口级权限 | 「用户—角色—权限」三表建模，`sys_permission` 同时承载 API 权限点与菜单权限；Spring Security `@PreAuthorize("hasAuthority('ticket:claim')")` 校验 |
| 无状态鉴权 | Spring Security + JWT（jjwt 0.11.5），`JwtAuthenticationFilter` 解析 Token 后写入 `SecurityContext` |
| 权限缓存 | 登录/每次鉴权读取 `perm:user:{userId}`（Redis，TTL 30 分钟），未命中时回源三表关联查询并回填；Redis 异常自动降级查库 |
| 工单状态机 | `TicketStateMachine` 以迁移表集中约束「待受理 → 处理中 → 待验收 → 已关闭/已驳回」，非法迁移直接抛 409 |
| 并发领取 | `TicketMapper.claim` 带 `version` 乐观锁与 `status='PENDING_ACCEPT'` 条件更新，失败最多重试 3 次，保证同一工单不被重复领取 |
| 流转日志 | 每次状态迁移写入 `ticket_log`，可追溯操作人、前后状态与备注 |
| AI 故障分类 | 建单时调用 OpenAI 兼容接口输出分类与处理建议；接口超时/报错/未配置时自动降级为关键词规则，不阻断建单 |
| 部署 | Docker Compose 编排 5 个服务（mysql / redis / backend / frontend / ai-mock）；GitHub Actions 构建镜像并 SSH 部署 |

## 目录结构

```
01-ops-ticket-platform/
├── backend/                 # Spring Boot 2.7 + Java 8
│   └── src/main/java/com/liuxi/ops/
│       ├── controller/      # AuthController / TicketController
│       ├── service/         # TicketService / PermissionService / AuthService / ai
│       ├── statemachine/    # TicketStateMachine
│       ├── mapper/          # MyBatis-Plus Mapper（含乐观锁 SQL）
│       ├── security/        # JwtUtil / JwtAuthenticationFilter / SecurityConfig
│       └── domain/          # 枚举与实体
├── frontend/                # React 18 + TS + Vite
├── mock-ai/                 # 本地联调用的 LLM 模拟服务
├── docker-compose.yml       # 5 个服务一键编排
└── .github/workflows/ci.yml # 单测、前端构建、镜像推送、部署
```

## 本地启动

### 方式一：Docker Compose（推荐）

```bash
docker compose up -d --build
# 前端 http://localhost ，后端 http://localhost:8080 ，Mock AI http://localhost:8090
```

默认账号（密码均为 `123456`）：

| 账号 | 角色 | 权限 |
| --- | --- | --- |
| `admin` | 管理员 | 全部权限（含用户管理菜单） |
| `engineer` | 运维工程师 | 建单、查看、领取、处理/验收 |
| `reporter` | 报障用户 | 建单、查看 |

### 方式二：本地开发

```bash
# 1. 启动 MySQL / Redis（或只起依赖：docker compose up -d mysql redis ai-mock）
# 2. 初始化库表：mysql -uroot -p < backend/src/main/resources/schema.sql
# 3. 后端（需要 JDK 8+ 与 Maven）
cd backend && mvn spring-boot:run
# 4. 前端
cd frontend && npm install && npm run dev
```

后端配置全部支持环境变量覆盖：`MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DB`、`MYSQL_USER`、`MYSQL_PASSWORD`、`REDIS_HOST`、`REDIS_PORT`、`JWT_SECRET`、`AI_BASE_URL`、`AI_API_KEY`、`AI_MODEL`。

## 接口一览

| 方法 | 路径 | 权限点 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/auth/login` | 公开 | 登录，返回 JWT、权限点、菜单 |
| POST | `/api/tickets` | `ticket:create` | 创建工单（同步 AI 分类） |
| GET | `/api/tickets` | `ticket:view` | 分页查询，支持按状态过滤 |
| GET | `/api/tickets/{id}` | `ticket:view` | 工单详情（含当前可执行动作） |
| POST | `/api/tickets/{id}/claim` | `ticket:claim` | 乐观锁领取工单 |
| POST | `/api/tickets/{id}/actions` | `ticket:handle` | 执行状态流转动作（SUBMIT / APPROVE / REJECT / TRANSFER） |
| GET | `/api/tickets/{id}/logs` | `ticket:view` | 流转日志 |

```bash
# 登录
curl -s -X POST http://localhost:8080/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"engineer","password":"123456"}'

# 建单
curl -s -X POST http://localhost:8080/api/tickets \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"title":"核心交换机断网","content":"业务部反馈无法上网，DNS 解析失败","priority":"HIGH"}'

# 领取（并发下只有一个请求成功，其余返回 409）
curl -s -X POST http://localhost:8080/api/tickets/1/claim -H "Authorization: Bearer $TOKEN"
```

## 状态机

```
PENDING_ACCEPT(待受理) --ACCEPT--> PROCESSING(处理中)
PENDING_ACCEPT(待受理) --REJECT--> REJECTED(已驳回)
PROCESSING(处理中)     --SUBMIT--> PENDING_ACCEPTANCE(待验收)
PROCESSING(处理中)     --TRANSFER--> PENDING_ACCEPT(待受理)
PENDING_ACCEPTANCE     --APPROVE--> CLOSED(已关闭)
PENDING_ACCEPTANCE     --REJECT--> PROCESSING(处理中)
```

## 测试

```bash
cd backend && mvn test
```

- `TicketStateMachineTest`：参数化覆盖 6 条合法迁移与 10 条非法迁移
- `TicketServiceTest`：Mockito 验证领取成功、冲突重试、3 次失败后抛 409、提交验收、非法迁移拦截
- `PermissionServiceTest`：缓存命中不查库、未命中回源并回填、空权限缓存、权限变更失效
- `LlmTicketClassifierTest`：未配置模型时的规则兜底分类

## 简历口径对照（如实说明）

- 200 并发领取同一工单无重复分配：由 `version` 乐观锁 + `status='PENDING_ACCEPT'` 条件更新 + 最多 3 次重试保证；压测脚本与结果请在自己的部署环境中用 `wrk`/`JMeter` 复现并记录。
- 权限校验 45ms → 5ms、P95 180ms 等数字依赖具体机器与数据量，仓库中不内置压测报告，请以实测为准。

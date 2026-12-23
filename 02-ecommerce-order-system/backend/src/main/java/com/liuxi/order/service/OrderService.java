package com.liuxi.order.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.liuxi.order.common.BizException;
import com.liuxi.order.domain.OrderAction;
import com.liuxi.order.domain.OrderStatus;
import com.liuxi.order.domain.entity.Order;
import com.liuxi.order.domain.entity.OrderLog;
import com.liuxi.order.domain.entity.Product;
import com.liuxi.order.dto.CreateOrderRequest;
import com.liuxi.order.dto.OrderVO;
import com.liuxi.order.dto.PayCallbackRequest;
import com.liuxi.order.mapper.OrderLogMapper;
import com.liuxi.order.mapper.OrderMapper;
import com.liuxi.order.mapper.ProductMapper;
import com.liuxi.order.statemachine.OrderStateMachine;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.concurrent.ThreadLocalRandom;

/**
 * 订单核心链路：创建、支付回调、取消、发货、确认收货。
 * 状态流转统一经过 OrderStateMachine，落库统一经过带 version 的条件更新；
 * 支付回调使用 Redis SETNX 幂等键，保证渠道重复通知不会重复扣减或重复记账。
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class OrderService {

    public static final String PAY_IDEMPOTENT_PREFIX = "pay:callback:";

    private static final DateTimeFormatter NO_FORMATTER = DateTimeFormatter.ofPattern("yyyyMMddHHmmssSSS");

    private final OrderMapper orderMapper;

    private final OrderLogMapper orderLogMapper;

    private final ProductMapper productMapper;

    private final StockService stockService;

    private final StringRedisTemplate redisTemplate;

    private final TransactionTemplate transactionTemplate;

    @Value("${app.order.pay-idempotent-hours:24}")
    private long payIdempotentHours;

    /**
     * 创建订单：先在事务外完成库存扣减（乐观锁重试），再在事务内落订单与日志；落单失败则回补库存。
     */
    public OrderVO createOrder(CreateOrderRequest request) {
        final Product product = productMapper.selectById(request.getProductId());
        if (product == null) {
            throw BizException.notFound("商品不存在");
        }
        final int quantity = request.getQuantity();
        stockService.deductWithRetry(product.getId(), quantity);
        try {
            return transactionTemplate.execute(status -> {
                LocalDateTime now = LocalDateTime.now();
                Order order = Order.builder()
                        .orderNo(generateOrderNo(now))
                        .userId(request.getUserId())
                        .productId(product.getId())
                        .quantity(quantity)
                        .amount(product.getPrice().multiply(BigDecimal.valueOf(quantity)))
                        .status(OrderStatus.PENDING_PAY.name())
                        .version(0)
                        .createdAt(now)
                        .updatedAt(now)
                        .build();
                orderMapper.insert(order);
                recordLog(order.getId(), "CREATE", null, OrderStatus.PENDING_PAY, "创建订单");
                return OrderVO.from(order);
            });
        } catch (RuntimeException e) {
            // 建单失败补偿：回补已扣减的库存，避免库存泄漏
            stockService.restore(product.getId(), quantity);
            throw e;
        }
    }

    /**
     * 支付回调：SETNX 幂等防重；同一订单重复通知直接返回当前状态，不重复记账。
     */
    public OrderVO payCallback(PayCallbackRequest request) {
        String idempotentKey = PAY_IDEMPOTENT_PREFIX + request.getOrderNo() + ":" + request.getTradeNo();
        Boolean first = redisTemplate.opsForValue().setIfAbsent(idempotentKey, "1", Duration.ofHours(payIdempotentHours));
        if (!Boolean.TRUE.equals(first)) {
            log.info("duplicate pay callback ignored, orderNo={}, tradeNo={}", request.getOrderNo(), request.getTradeNo());
            return OrderVO.from(requireByOrderNo(request.getOrderNo()));
        }
        try {
            return transactionTemplate.execute(status -> {
                Order order = requireByOrderNo(request.getOrderNo());
                OrderStatus current = OrderStatus.valueOf(order.getStatus());
                if (current != OrderStatus.PENDING_PAY) {
                    log.info("order {} already in status {}, skip pay callback", order.getOrderNo(), current);
                    return OrderVO.from(order);
                }
                transit(order, OrderAction.PAY, "支付回调 tradeNo=" + request.getTradeNo());
                return OrderVO.from(orderMapper.selectById(order.getId()));
            });
        } catch (RuntimeException e) {
            // 处理失败释放幂等键，允许支付渠道重试
            redisTemplate.delete(idempotentKey);
            throw e;
        }
    }

    /**
     * 取消订单：状态迁移与库存回补在同一事务内完成，任何一步失败整体回滚。
     */
    public OrderVO cancel(String orderNo) {
        return transactionTemplate.execute(status -> {
            Order order = requireByOrderNo(orderNo);
            transit(order, OrderAction.CANCEL, "用户取消订单");
            stockService.restore(order.getProductId(), order.getQuantity());
            log.info("order {} cancelled, restored product {} x {}", orderNo, order.getProductId(), order.getQuantity());
            return OrderVO.from(orderMapper.selectById(order.getId()));
        });
    }

    public OrderVO ship(String orderNo) {
        return transactionTemplate.execute(status -> {
            Order order = requireByOrderNo(orderNo);
            transit(order, OrderAction.SHIP, "商家发货");
            return OrderVO.from(orderMapper.selectById(order.getId()));
        });
    }

    public OrderVO confirm(String orderNo) {
        return transactionTemplate.execute(status -> {
            Order order = requireByOrderNo(orderNo);
            transit(order, OrderAction.CONFIRM, "用户确认收货");
            return OrderVO.from(orderMapper.selectById(order.getId()));
        });
    }

    public OrderVO detail(String orderNo) {
        return OrderVO.from(requireByOrderNo(orderNo));
    }

    private Order requireByOrderNo(String orderNo) {
        Order order = orderMapper.selectOne(new LambdaQueryWrapper<Order>().eq(Order::getOrderNo, orderNo));
        if (order == null) {
            throw BizException.notFound("订单不存在");
        }
        return order;
    }

    private void transit(Order order, OrderAction action, String remark) {
        OrderStatus from = OrderStatus.valueOf(order.getStatus());
        OrderStatus to = OrderStateMachine.next(from, action);
        int rows = orderMapper.transit(order.getId(), order.getVersion(), from.name(), to.name(), LocalDateTime.now());
        if (rows != 1) {
            throw BizException.conflict("订单状态已变化，请刷新后重试");
        }
        recordLog(order.getId(), action.name(), from, to, remark);
    }

    private void recordLog(Long orderId, String action, OrderStatus from, OrderStatus to, String remark) {
        OrderLog orderLog = new OrderLog();
        orderLog.setOrderId(orderId);
        orderLog.setAction(action);
        orderLog.setFromStatus(from == null ? null : from.name());
        orderLog.setToStatus(to.name());
        orderLog.setRemark(remark);
        orderLog.setCreatedAt(LocalDateTime.now());
        orderLogMapper.insert(orderLog);
    }

    private String generateOrderNo(LocalDateTime now) {
        return "O" + now.format(NO_FORMATTER) + ThreadLocalRandom.current().nextInt(100, 999);
    }
}

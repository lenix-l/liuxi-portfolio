package com.liuxi.order.dto;

import com.liuxi.order.domain.OrderAction;
import com.liuxi.order.domain.OrderStatus;
import com.liuxi.order.domain.entity.Order;
import com.liuxi.order.statemachine.OrderStateMachine;
import lombok.Data;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.Set;

@Data
public class OrderVO {

    private Long id;
    private String orderNo;
    private Long userId;
    private Long productId;
    private Integer quantity;
    private BigDecimal amount;
    private String status;
    private String statusDesc;
    private Integer version;
    private LocalDateTime createdAt;
    private LocalDateTime paidAt;
    private Set<OrderAction> allowedActions;

    public static OrderVO from(Order o) {
        OrderVO vo = new OrderVO();
        vo.id = o.getId();
        vo.orderNo = o.getOrderNo();
        vo.userId = o.getUserId();
        vo.productId = o.getProductId();
        vo.quantity = o.getQuantity();
        vo.amount = o.getAmount();
        vo.status = o.getStatus();
        OrderStatus status = OrderStatus.valueOf(o.getStatus());
        vo.statusDesc = status.getDesc();
        vo.version = o.getVersion();
        vo.createdAt = o.getCreatedAt();
        vo.paidAt = o.getPaidAt();
        vo.allowedActions = OrderStateMachine.allowedActions(status);
        return vo;
    }
}

package com.liuxi.order.domain;

import lombok.Getter;

/**
 * 订单状态：待支付 → 已支付 → 已发货 → 已完成 / 已取消。
 */
@Getter
public enum OrderStatus {

    PENDING_PAY("待支付"),
    PAID("已支付"),
    SHIPPED("已发货"),
    COMPLETED("已完成"),
    CANCELLED("已取消");

    private final String desc;

    OrderStatus(String desc) {
        this.desc = desc;
    }
}

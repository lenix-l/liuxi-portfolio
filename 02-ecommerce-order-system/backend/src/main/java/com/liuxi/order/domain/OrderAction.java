package com.liuxi.order.domain;

import lombok.Getter;

@Getter
public enum OrderAction {

    PAY("支付成功"),
    CANCEL("取消订单"),
    SHIP("发货"),
    CONFIRM("确认收货");

    private final String desc;

    OrderAction(String desc) {
        this.desc = desc;
    }
}

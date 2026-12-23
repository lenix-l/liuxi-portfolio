package com.liuxi.order.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;

/**
 * 支付渠道回调入参：orderNo + tradeNo 唯一确定一次支付回调。
 */
@Data
public class PayCallbackRequest {

    @NotBlank(message = "订单号不能为空")
    private String orderNo;

    @NotBlank(message = "渠道交易号不能为空")
    private String tradeNo;
}

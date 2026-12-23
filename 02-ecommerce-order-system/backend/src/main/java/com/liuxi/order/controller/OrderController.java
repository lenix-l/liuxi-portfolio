package com.liuxi.order.controller;

import com.liuxi.order.common.Result;
import com.liuxi.order.dto.CreateOrderRequest;
import com.liuxi.order.dto.OrderVO;
import com.liuxi.order.dto.PayCallbackRequest;
import com.liuxi.order.service.OrderService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import javax.validation.Valid;

@RestController
@RequestMapping("/api/orders")
@RequiredArgsConstructor
public class OrderController {

    private final OrderService orderService;

    @PostMapping
    public Result<OrderVO> create(@Valid @RequestBody CreateOrderRequest request) {
        return Result.ok(orderService.createOrder(request));
    }

    @PostMapping("/pay-callback")
    public Result<OrderVO> payCallback(@Valid @RequestBody PayCallbackRequest request) {
        return Result.ok(orderService.payCallback(request));
    }

    @PostMapping("/{orderNo}/cancel")
    public Result<OrderVO> cancel(@PathVariable String orderNo) {
        return Result.ok(orderService.cancel(orderNo));
    }

    @PostMapping("/{orderNo}/ship")
    public Result<OrderVO> ship(@PathVariable String orderNo) {
        return Result.ok(orderService.ship(orderNo));
    }

    @PostMapping("/{orderNo}/confirm")
    public Result<OrderVO> confirm(@PathVariable String orderNo) {
        return Result.ok(orderService.confirm(orderNo));
    }

    @GetMapping("/{orderNo}")
    public Result<OrderVO> detail(@PathVariable String orderNo) {
        return Result.ok(orderService.detail(orderNo));
    }
}

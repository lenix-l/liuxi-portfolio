package com.liuxi.order.statemachine;

import com.liuxi.order.common.BizException;
import com.liuxi.order.domain.OrderAction;
import com.liuxi.order.domain.OrderStatus;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.util.EnumSet;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class OrderStateMachineTest {

    @ParameterizedTest(name = "[{index}] {0} --{1}--> {2}")
    @CsvSource({
            "PENDING_PAY, PAY, PAID",
            "PENDING_PAY, CANCEL, CANCELLED",
            "PAID, SHIP, SHIPPED",
            "SHIPPED, CONFIRM, COMPLETED"
    })
    @DisplayName("合法迁移按迁移表返回目标状态")
    void legalTransitions(OrderStatus from, OrderAction action, OrderStatus expected) {
        assertEquals(expected, OrderStateMachine.next(from, action));
        assertTrue(OrderStateMachine.canTransfer(from, action));
    }

    @ParameterizedTest(name = "[{index}] {0} --{1}--> 非法")
    @CsvSource({
            "PENDING_PAY, SHIP",
            "PENDING_PAY, CONFIRM",
            "PAID, PAY",
            "PAID, CANCEL",
            "PAID, CONFIRM",
            "SHIPPED, PAY",
            "SHIPPED, CANCEL",
            "SHIPPED, SHIP",
            "COMPLETED, CANCEL",
            "COMPLETED, PAY",
            "CANCELLED, PAY",
            "CANCELLED, SHIP",
            "CANCELLED, CONFIRM"
    })
    @DisplayName("非法迁移一律被状态机拒绝")
    void illegalTransitions(OrderStatus from, OrderAction action) {
        assertFalse(OrderStateMachine.canTransfer(from, action));
        assertThrows(BizException.class, () -> OrderStateMachine.next(from, action));
    }

    @Test
    @DisplayName("待支付状态可支付或取消，终态无可用动作")
    void allowedActions() {
        assertEquals(EnumSet.of(OrderAction.PAY, OrderAction.CANCEL),
                OrderStateMachine.allowedActions(OrderStatus.PENDING_PAY));
        assertTrue(OrderStateMachine.allowedActions(OrderStatus.COMPLETED).isEmpty());
        assertTrue(OrderStateMachine.allowedActions(OrderStatus.CANCELLED).isEmpty());
    }
}

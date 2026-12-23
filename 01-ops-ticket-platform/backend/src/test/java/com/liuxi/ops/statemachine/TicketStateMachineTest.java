package com.liuxi.ops.statemachine;

import com.liuxi.ops.common.BizException;
import com.liuxi.ops.domain.TicketAction;
import com.liuxi.ops.domain.TicketStatus;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.util.EnumSet;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TicketStateMachineTest {

    @ParameterizedTest(name = "[{index}] {0} --{1}--> {2}")
    @CsvSource({
            "PENDING_ACCEPT, ACCEPT, PROCESSING",
            "PENDING_ACCEPT, REJECT, REJECTED",
            "PROCESSING, SUBMIT, PENDING_ACCEPTANCE",
            "PROCESSING, TRANSFER, PENDING_ACCEPT",
            "PENDING_ACCEPTANCE, APPROVE, CLOSED",
            "PENDING_ACCEPTANCE, REJECT, PROCESSING"
    })
    @DisplayName("合法迁移按迁移表返回目标状态")
    void legalTransitions(TicketStatus from, TicketAction action, TicketStatus expected) {
        assertEquals(expected, TicketStateMachine.next(from, action));
        assertTrue(TicketStateMachine.canTransfer(from, action));
    }

    @ParameterizedTest(name = "[{index}] {0} --{1}--> 非法")
    @CsvSource({
            "PENDING_ACCEPT, SUBMIT",
            "PENDING_ACCEPT, APPROVE",
            "PROCESSING, ACCEPT",
            "PROCESSING, APPROVE",
            "PENDING_ACCEPTANCE, ACCEPT",
            "PENDING_ACCEPTANCE, SUBMIT",
            "CLOSED, ACCEPT",
            "CLOSED, SUBMIT",
            "REJECTED, ACCEPT",
            "REJECTED, REJECT"
    })
    @DisplayName("非法迁移一律被状态机拒绝")
    void illegalTransitions(TicketStatus from, TicketAction action) {
        assertFalse(TicketStateMachine.canTransfer(from, action));
        assertThrows(BizException.class, () -> TicketStateMachine.next(from, action));
    }

    @Test
    @DisplayName("终态没有任何可执行动作")
    void terminalStatesHaveNoActions() {
        assertTrue(TicketStateMachine.allowedActions(TicketStatus.CLOSED).isEmpty());
        assertTrue(TicketStateMachine.allowedActions(TicketStatus.REJECTED).isEmpty());
    }

    @Test
    @DisplayName("待受理状态可执行领取与驳回")
    void pendingAcceptActions() {
        assertEquals(EnumSet.of(TicketAction.ACCEPT, TicketAction.REJECT),
                TicketStateMachine.allowedActions(TicketStatus.PENDING_ACCEPT));
    }
}

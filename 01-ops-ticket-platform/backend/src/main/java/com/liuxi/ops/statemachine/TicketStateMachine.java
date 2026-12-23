package com.liuxi.ops.statemachine;

import com.liuxi.ops.common.BizException;
import com.liuxi.ops.domain.TicketAction;
import com.liuxi.ops.domain.TicketStatus;

import java.util.Collections;
import java.util.EnumMap;
import java.util.EnumSet;
import java.util.Map;
import java.util.Set;

/**
 * 工单状态机：以"迁移表"集中约束合法流转，任何业务代码都不能绕过它直接改状态。
 *
 * <pre>
 * PENDING_ACCEPT --ACCEPT--> PROCESSING
 * PENDING_ACCEPT --REJECT--> REJECTED
 * PROCESSING     --SUBMIT--> PENDING_ACCEPTANCE
 * PROCESSING     --TRANSFER--> PENDING_ACCEPT
 * PENDING_ACCEPTANCE --APPROVE--> CLOSED
 * PENDING_ACCEPTANCE --REJECT--> PROCESSING
 * </pre>
 */
public final class TicketStateMachine {

    private static final Map<TicketStatus, Map<TicketAction, TicketStatus>> TABLE =
            new EnumMap<>(TicketStatus.class);

    static {
        Map<TicketAction, TicketStatus> pendingAccept = new EnumMap<>(TicketAction.class);
        pendingAccept.put(TicketAction.ACCEPT, TicketStatus.PROCESSING);
        pendingAccept.put(TicketAction.REJECT, TicketStatus.REJECTED);
        TABLE.put(TicketStatus.PENDING_ACCEPT, pendingAccept);

        Map<TicketAction, TicketStatus> processing = new EnumMap<>(TicketAction.class);
        processing.put(TicketAction.SUBMIT, TicketStatus.PENDING_ACCEPTANCE);
        processing.put(TicketAction.TRANSFER, TicketStatus.PENDING_ACCEPT);
        TABLE.put(TicketStatus.PROCESSING, processing);

        Map<TicketAction, TicketStatus> pendingAcceptance = new EnumMap<>(TicketAction.class);
        pendingAcceptance.put(TicketAction.APPROVE, TicketStatus.CLOSED);
        pendingAcceptance.put(TicketAction.REJECT, TicketStatus.PROCESSING);
        TABLE.put(TicketStatus.PENDING_ACCEPTANCE, pendingAcceptance);

        TABLE.put(TicketStatus.CLOSED, Collections.<TicketAction, TicketStatus>emptyMap());
        TABLE.put(TicketStatus.REJECTED, Collections.<TicketAction, TicketStatus>emptyMap());
    }

    private TicketStateMachine() {
    }

    public static boolean canTransfer(TicketStatus current, TicketAction action) {
        if (current == null || action == null) {
            return false;
        }
        Map<TicketAction, TicketStatus> next = TABLE.get(current);
        return next != null && next.containsKey(action);
    }

    public static TicketStatus next(TicketStatus current, TicketAction action) {
        if (!canTransfer(current, action)) {
            throw BizException.conflict("非法状态迁移：" + (current == null ? "null" : current.getDesc())
                    + " 不允许执行 " + (action == null ? "null" : action.getDesc()));
        }
        return TABLE.get(current).get(action);
    }

    public static Set<TicketAction> allowedActions(TicketStatus current) {
        if (current == null) {
            return Collections.emptySet();
        }
        Map<TicketAction, TicketStatus> next = TABLE.get(current);
        if (next == null || next.isEmpty()) {
            return Collections.emptySet();
        }
        return EnumSet.copyOf(next.keySet());
    }
}

package com.liuxi.order.statemachine;

import com.liuxi.order.common.BizException;
import com.liuxi.order.domain.OrderAction;
import com.liuxi.order.domain.OrderStatus;

import java.util.Collections;
import java.util.EnumMap;
import java.util.EnumSet;
import java.util.Map;
import java.util.Set;

/**
 * 订单状态机：用迁移表约束合法流转，避免在 Service 里散落 if-else 判断状态。
 *
 * <pre>
 * PENDING_PAY --PAY--> PAID
 * PENDING_PAY --CANCEL--> CANCELLED
 * PAID        --SHIP--> SHIPPED
 * SHIPPED     --CONFIRM--> COMPLETED
 * </pre>
 */
public final class OrderStateMachine {

    private static final Map<OrderStatus, Map<OrderAction, OrderStatus>> TABLE =
            new EnumMap<>(OrderStatus.class);

    static {
        Map<OrderAction, OrderStatus> pendingPay = new EnumMap<>(OrderAction.class);
        pendingPay.put(OrderAction.PAY, OrderStatus.PAID);
        pendingPay.put(OrderAction.CANCEL, OrderStatus.CANCELLED);
        TABLE.put(OrderStatus.PENDING_PAY, pendingPay);

        Map<OrderAction, OrderStatus> paid = new EnumMap<>(OrderAction.class);
        paid.put(OrderAction.SHIP, OrderStatus.SHIPPED);
        TABLE.put(OrderStatus.PAID, paid);

        Map<OrderAction, OrderStatus> shipped = new EnumMap<>(OrderAction.class);
        shipped.put(OrderAction.CONFIRM, OrderStatus.COMPLETED);
        TABLE.put(OrderStatus.SHIPPED, shipped);

        TABLE.put(OrderStatus.COMPLETED, Collections.<OrderAction, OrderStatus>emptyMap());
        TABLE.put(OrderStatus.CANCELLED, Collections.<OrderAction, OrderStatus>emptyMap());
    }

    private OrderStateMachine() {
    }

    public static boolean canTransfer(OrderStatus current, OrderAction action) {
        if (current == null || action == null) {
            return false;
        }
        Map<OrderAction, OrderStatus> next = TABLE.get(current);
        return next != null && next.containsKey(action);
    }

    public static OrderStatus next(OrderStatus current, OrderAction action) {
        if (!canTransfer(current, action)) {
            throw BizException.conflict("非法状态迁移：" + (current == null ? "null" : current.getDesc())
                    + " 不允许执行 " + (action == null ? "null" : action.getDesc()));
        }
        return TABLE.get(current).get(action);
    }

    public static Set<OrderAction> allowedActions(OrderStatus current) {
        if (current == null) {
            return Collections.emptySet();
        }
        Map<OrderAction, OrderStatus> next = TABLE.get(current);
        if (next == null || next.isEmpty()) {
            return Collections.emptySet();
        }
        return EnumSet.copyOf(next.keySet());
    }
}

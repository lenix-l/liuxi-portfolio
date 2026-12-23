package com.liuxi.ops.domain;

import lombok.Getter;

/**
 * 工单状态：待受理 → 处理中 → 待验收 → 已关闭 / 已驳回。
 */
@Getter
public enum TicketStatus {

    PENDING_ACCEPT("待受理"),
    PROCESSING("处理中"),
    PENDING_ACCEPTANCE("待验收"),
    CLOSED("已关闭"),
    REJECTED("已驳回");

    private final String desc;

    TicketStatus(String desc) {
        this.desc = desc;
    }
}

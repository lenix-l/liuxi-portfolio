package com.liuxi.ops.domain;

import lombok.Getter;

/**
 * 工单动作：驱动状态机的合法迁移。
 */
@Getter
public enum TicketAction {

    ACCEPT("受理/领取"),
    SUBMIT("提交验收"),
    APPROVE("验收通过"),
    REJECT("驳回"),
    TRANSFER("转派");

    private final String desc;

    TicketAction(String desc) {
        this.desc = desc;
    }
}

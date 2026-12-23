package com.liuxi.ops.dto;

import com.liuxi.ops.domain.TicketAction;
import com.liuxi.ops.domain.TicketStatus;
import com.liuxi.ops.domain.entity.Ticket;
import com.liuxi.ops.statemachine.TicketStateMachine;
import lombok.Data;

import java.time.LocalDateTime;
import java.util.Set;

@Data
public class TicketVO {

    private Long id;
    private String ticketNo;
    private String title;
    private String content;
    private String category;
    private String priority;
    private String status;
    private String statusDesc;
    private Long creatorId;
    private Long assigneeId;
    private Integer version;
    private String aiCategory;
    private String aiSuggestion;
    private LocalDateTime createdAt;
    private LocalDateTime updatedAt;
    private LocalDateTime acceptedAt;
    private LocalDateTime finishedAt;
    /** 当前状态下允许的动作，前端据此渲染按钮 */
    private Set<TicketAction> allowedActions;

    public static TicketVO from(Ticket t) {
        TicketVO vo = new TicketVO();
        vo.id = t.getId();
        vo.ticketNo = t.getTicketNo();
        vo.title = t.getTitle();
        vo.content = t.getContent();
        vo.category = t.getCategory();
        vo.priority = t.getPriority();
        vo.status = t.getStatus();
        vo.creatorId = t.getCreatorId();
        vo.assigneeId = t.getAssigneeId();
        vo.version = t.getVersion();
        vo.aiCategory = t.getAiCategory();
        vo.aiSuggestion = t.getAiSuggestion();
        vo.createdAt = t.getCreatedAt();
        vo.updatedAt = t.getUpdatedAt();
        vo.acceptedAt = t.getAcceptedAt();
        vo.finishedAt = t.getFinishedAt();
        TicketStatus status = TicketStatus.valueOf(t.getStatus());
        vo.statusDesc = status.getDesc();
        vo.allowedActions = TicketStateMachine.allowedActions(status);
        return vo;
    }
}

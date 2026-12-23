package com.liuxi.ops.dto;

import com.liuxi.ops.domain.TicketAction;
import lombok.Data;

import javax.validation.constraints.NotNull;
import javax.validation.constraints.Size;

@Data
public class TicketActionRequest {

    @NotNull(message = "动作不能为空")
    private TicketAction action;

    @Size(max = 255, message = "备注不能超过 255 个字符")
    private String remark;
}

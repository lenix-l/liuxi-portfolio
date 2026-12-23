package com.liuxi.ops.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;
import javax.validation.constraints.Pattern;
import javax.validation.constraints.Size;

@Data
public class TicketCreateRequest {

    @NotBlank(message = "标题不能为空")
    @Size(max = 128, message = "标题不能超过 128 个字符")
    private String title;

    @NotBlank(message = "问题描述不能为空")
    @Size(max = 5000, message = "问题描述不能超过 5000 个字符")
    private String content;

    @Pattern(regexp = "LOW|MEDIUM|HIGH|URGENT", message = "优先级只能是 LOW/MEDIUM/HIGH/URGENT")
    private String priority = "MEDIUM";
}

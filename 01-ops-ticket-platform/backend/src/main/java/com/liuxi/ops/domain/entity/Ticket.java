package com.liuxi.ops.domain.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import com.baomidou.mybatisplus.annotation.Version;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.LocalDateTime;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
@TableName("ops_ticket")
public class Ticket {

    @TableId(type = IdType.AUTO)
    private Long id;

    private String ticketNo;

    private String title;

    private String content;

    private String category;

    private String priority;

    private String status;

    private Long creatorId;

    private Long assigneeId;

    /** 乐观锁版本号：领取与状态流转均校验该字段，避免并发重复领取 */
    @Version
    private Integer version;

    private String aiCategory;

    private String aiSuggestion;

    private LocalDateTime createdAt;

    private LocalDateTime updatedAt;

    private LocalDateTime acceptedAt;

    private LocalDateTime finishedAt;
}

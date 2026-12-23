package com.liuxi.ops.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.liuxi.ops.common.BizException;
import com.liuxi.ops.domain.TicketAction;
import com.liuxi.ops.domain.TicketStatus;
import com.liuxi.ops.domain.entity.Ticket;
import com.liuxi.ops.domain.entity.TicketLog;
import com.liuxi.ops.dto.PageResult;
import com.liuxi.ops.dto.TicketActionRequest;
import com.liuxi.ops.dto.TicketCreateRequest;
import com.liuxi.ops.dto.TicketVO;
import com.liuxi.ops.mapper.TicketLogMapper;
import com.liuxi.ops.mapper.TicketMapper;
import com.liuxi.ops.service.ai.AiTicketClassifier;
import com.liuxi.ops.statemachine.TicketStateMachine;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.concurrent.ThreadLocalRandom;
import java.util.stream.Collectors;

@Slf4j
@Service
@RequiredArgsConstructor
public class TicketService {

    /** 乐观锁领取失败后的最大重试次数 */
    public static final int MAX_CLAIM_RETRY = 3;

    private static final DateTimeFormatter NO_FORMATTER = DateTimeFormatter.ofPattern("yyyyMMddHHmmss");

    private final TicketMapper ticketMapper;

    private final TicketLogMapper ticketLogMapper;

    private final AiTicketClassifier aiTicketClassifier;

    /**
     * 创建工单：同步调用 AI 做故障分类（失败自动降级为规则分类，不阻断建单）。
     */
    @Transactional(rollbackFor = Exception.class)
    public TicketVO create(TicketCreateRequest request, Long creatorId) {
        AiTicketClassifier.Classification classification = aiTicketClassifier.classify(request.getTitle(), request.getContent());
        LocalDateTime now = LocalDateTime.now();
        Ticket ticket = Ticket.builder()
                .ticketNo(generateTicketNo(now))
                .title(request.getTitle())
                .content(request.getContent())
                .category(classification.getCategory())
                .priority(StringUtils.hasText(request.getPriority()) ? request.getPriority() : "MEDIUM")
                .status(TicketStatus.PENDING_ACCEPT.name())
                .creatorId(creatorId)
                .version(0)
                .aiCategory(classification.getCategory())
                .aiSuggestion(classification.getSuggestion())
                .createdAt(now)
                .updatedAt(now)
                .build();
        ticketMapper.insert(ticket);
        return TicketVO.from(ticketMapper.selectById(ticket.getId()));
    }

    /**
     * 领取工单：基于 version 的乐观锁 + 最多 3 次重试，保证并发下同一张工单只会被一个人领到。
     * 不开启事务，保证每次重试都能读到最新版本号。
     */
    public TicketVO claim(Long ticketId, Long userId) {
        for (int attempt = 1; attempt <= MAX_CLAIM_RETRY; attempt++) {
            Ticket ticket = ticketMapper.selectById(ticketId);
            if (ticket == null) {
                throw BizException.notFound("工单不存在");
            }
            TicketStatus current = TicketStatus.valueOf(ticket.getStatus());
            if (current != TicketStatus.PENDING_ACCEPT) {
                throw BizException.conflict("工单当前状态为「" + current.getDesc() + "」，无法领取");
            }
            LocalDateTime now = LocalDateTime.now();
            int rows = ticketMapper.claim(ticketId, userId, ticket.getVersion(), TicketStatus.PROCESSING.name(), now);
            if (rows == 1) {
                recordLog(ticketId, TicketAction.ACCEPT, TicketStatus.PENDING_ACCEPT, TicketStatus.PROCESSING, userId, "领取工单");
                log.info("ticket {} claimed by user {} at attempt {}", ticketId, userId, attempt);
                return TicketVO.from(ticketMapper.selectById(ticketId));
            }
            log.info("ticket {} claim conflict at attempt {}, version={}", ticketId, attempt, ticket.getVersion());
        }
        throw BizException.conflict("工单已被他人领取，请刷新后重试");
    }

    /**
     * 执行状态流转动作：合法性完全由 TicketStateMachine 判定，更新时再次校验 version。
     */
    @Transactional(rollbackFor = Exception.class)
    public TicketVO execute(Long ticketId, TicketActionRequest request, Long operatorId) {
        Ticket ticket = ticketMapper.selectById(ticketId);
        if (ticket == null) {
            throw BizException.notFound("工单不存在");
        }
        TicketStatus current = TicketStatus.valueOf(ticket.getStatus());
        TicketAction action = request.getAction();
        if (action == TicketAction.ACCEPT) {
            // 领取走独立的乐观锁逻辑
            return claim(ticketId, operatorId);
        }
        TicketStatus next = TicketStateMachine.next(current, action);
        LocalDateTime now = LocalDateTime.now();
        int rows;
        if (action == TicketAction.TRANSFER) {
            rows = ticketMapper.transferBack(ticketId, ticket.getVersion(), now);
        } else {
            rows = ticketMapper.transition(ticketId, ticket.getVersion(), next.name(), now);
        }
        if (rows != 1) {
            throw BizException.conflict("工单状态已变化，请刷新后重试");
        }
        recordLog(ticketId, action, current, next, operatorId, request.getRemark());
        return TicketVO.from(ticketMapper.selectById(ticketId));
    }

    public TicketVO detail(Long ticketId) {
        Ticket ticket = ticketMapper.selectById(ticketId);
        if (ticket == null) {
            throw BizException.notFound("工单不存在");
        }
        return TicketVO.from(ticket);
    }

    public PageResult<TicketVO> page(String status, long page, long size) {
        Page<Ticket> p = new Page<>(page, size);
        LambdaQueryWrapper<Ticket> wrapper = new LambdaQueryWrapper<Ticket>()
                .eq(StringUtils.hasText(status), Ticket::getStatus, status)
                .orderByDesc(Ticket::getCreatedAt);
        Page<Ticket> result = ticketMapper.selectPage(p, wrapper);
        List<TicketVO> records = result.getRecords().stream().map(TicketVO::from).collect(Collectors.toList());
        return new PageResult<>(result.getTotal(), result.getCurrent(), result.getSize(), records);
    }

    private void recordLog(Long ticketId, TicketAction action, TicketStatus from, TicketStatus to, Long operatorId, String remark) {
        TicketLog ticketLog = new TicketLog();
        ticketLog.setTicketId(ticketId);
        ticketLog.setAction(action.name());
        ticketLog.setFromStatus(from.name());
        ticketLog.setToStatus(to.name());
        ticketLog.setOperatorId(operatorId);
        ticketLog.setRemark(remark);
        ticketLog.setCreatedAt(LocalDateTime.now());
        ticketLogMapper.insert(ticketLog);
    }

    private String generateTicketNo(LocalDateTime now) {
        return "T" + now.format(NO_FORMATTER) + ThreadLocalRandom.current().nextInt(1000, 9999);
    }
}

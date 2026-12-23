package com.liuxi.ops.service;

import com.liuxi.ops.common.BizException;
import com.liuxi.ops.domain.TicketAction;
import com.liuxi.ops.domain.TicketStatus;
import com.liuxi.ops.domain.entity.Ticket;
import com.liuxi.ops.dto.TicketActionRequest;
import com.liuxi.ops.dto.TicketVO;
import com.liuxi.ops.mapper.TicketLogMapper;
import com.liuxi.ops.mapper.TicketMapper;
import com.liuxi.ops.service.ai.AiTicketClassifier;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.LocalDateTime;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class TicketServiceTest {

    @Mock
    private TicketMapper ticketMapper;

    @Mock
    private TicketLogMapper ticketLogMapper;

    @Mock
    private AiTicketClassifier aiTicketClassifier;

    @InjectMocks
    private TicketService ticketService;

    private Ticket ticket(Long id, TicketStatus status, int version) {
        return Ticket.builder()
                .id(id)
                .ticketNo("T202612010001")
                .title("机房核心交换机无法上网")
                .content("业务部反馈无法访问内网系统")
                .category("NETWORK")
                .priority("HIGH")
                .status(status.name())
                .creatorId(3L)
                .version(version)
                .createdAt(LocalDateTime.now())
                .updatedAt(LocalDateTime.now())
                .build();
    }

    @Test
    @DisplayName("首次乐观锁更新成功即可领取工单，并写入流转日志")
    void claimSucceedsOnFirstAttempt() {
        Ticket pending = ticket(1L, TicketStatus.PENDING_ACCEPT, 0);
        Ticket processing = ticket(1L, TicketStatus.PROCESSING, 1);
        processing.setAssigneeId(2L);
        when(ticketMapper.selectById(1L)).thenReturn(pending, processing);
        when(ticketMapper.claim(eq(1L), eq(2L), eq(0), eq("PROCESSING"), any(LocalDateTime.class))).thenReturn(1);

        TicketVO vo = ticketService.claim(1L, 2L);

        assertEquals("PROCESSING", vo.getStatus());
        assertEquals(2L, vo.getAssigneeId());
        verify(ticketMapper, times(1)).claim(anyLong(), anyLong(), anyInt(), anyString(), any(LocalDateTime.class));
        verify(ticketLogMapper, times(1)).insert(any(com.liuxi.ops.domain.entity.TicketLog.class));
    }

    @Test
    @DisplayName("版本号冲突时重试，第二次成功仍可领取")
    void claimRetriesAfterVersionConflict() {
        Ticket pending = ticket(1L, TicketStatus.PENDING_ACCEPT, 0);
        Ticket processing = ticket(1L, TicketStatus.PROCESSING, 1);
        processing.setAssigneeId(2L);
        when(ticketMapper.selectById(1L)).thenReturn(pending, pending, processing);
        when(ticketMapper.claim(eq(1L), eq(2L), eq(0), eq("PROCESSING"), any(LocalDateTime.class))).thenReturn(0, 1);

        TicketVO vo = ticketService.claim(1L, 2L);

        assertEquals("PROCESSING", vo.getStatus());
        verify(ticketMapper, times(2)).claim(eq(1L), eq(2L), eq(0), eq("PROCESSING"), any(LocalDateTime.class));
    }

    @Test
    @DisplayName("连续 3 次乐观锁失败后抛出冲突异常，不会重复分配")
    void claimFailsAfterMaxRetries() {
        Ticket pending = ticket(1L, TicketStatus.PENDING_ACCEPT, 0);
        when(ticketMapper.selectById(1L)).thenReturn(pending);
        when(ticketMapper.claim(eq(1L), eq(2L), eq(0), eq("PROCESSING"), any(LocalDateTime.class))).thenReturn(0);

        BizException ex = assertThrows(BizException.class, () -> ticketService.claim(1L, 2L));

        assertEquals(409, ex.getCode());
        verify(ticketMapper, times(TicketService.MAX_CLAIM_RETRY))
                .claim(eq(1L), eq(2L), eq(0), eq("PROCESSING"), any(LocalDateTime.class));
        verify(ticketLogMapper, never()).insert(any());
    }

    @Test
    @DisplayName("已被领取的工单再次领取直接返回冲突")
    void claimRejectsNonPendingTicket() {
        when(ticketMapper.selectById(1L)).thenReturn(ticket(1L, TicketStatus.PROCESSING, 1));

        BizException ex = assertThrows(BizException.class, () -> ticketService.claim(1L, 2L));

        assertEquals(409, ex.getCode());
        verify(ticketMapper, never()).claim(anyLong(), anyLong(), anyInt(), anyString(), any(LocalDateTime.class));
    }

    @Test
    @DisplayName("提交验收：处理中 -> 待验收，并按版本号更新")
    void submitMovesTicketToPendingAcceptance() {
        when(ticketMapper.selectById(1L))
                .thenReturn(ticket(1L, TicketStatus.PROCESSING, 1), ticket(1L, TicketStatus.PENDING_ACCEPTANCE, 2));
        when(ticketMapper.transition(eq(1L), eq(1), eq("PENDING_ACCEPTANCE"), any(LocalDateTime.class))).thenReturn(1);

        TicketActionRequest request = new TicketActionRequest();
        request.setAction(TicketAction.SUBMIT);
        request.setRemark("已更换光模块并恢复链路");

        TicketVO vo = ticketService.execute(1L, request, 2L);

        assertEquals("PENDING_ACCEPTANCE", vo.getStatus());
        ArgumentCaptor<com.liuxi.ops.domain.entity.TicketLog> captor =
                ArgumentCaptor.forClass(com.liuxi.ops.domain.entity.TicketLog.class);
        verify(ticketLogMapper).insert(captor.capture());
        assertEquals("PROCESSING", captor.getValue().getFromStatus());
        assertEquals("PENDING_ACCEPTANCE", captor.getValue().getToStatus());
    }

    @Test
    @DisplayName("非法迁移在进入更新前就被状态机拦截")
    void illegalActionIsRejected() {
        when(ticketMapper.selectById(1L)).thenReturn(ticket(1L, TicketStatus.PENDING_ACCEPT, 0));

        TicketActionRequest request = new TicketActionRequest();
        request.setAction(TicketAction.APPROVE);

        assertThrows(BizException.class, () -> ticketService.execute(1L, request, 2L));
        verify(ticketMapper, never()).transition(anyLong(), anyInt(), anyString(), any(LocalDateTime.class));
    }
}

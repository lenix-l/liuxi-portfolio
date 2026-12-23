package com.liuxi.ops.controller;

import com.liuxi.ops.common.Result;
import com.liuxi.ops.domain.entity.TicketLog;
import com.liuxi.ops.dto.PageResult;
import com.liuxi.ops.dto.TicketActionRequest;
import com.liuxi.ops.dto.TicketCreateRequest;
import com.liuxi.ops.dto.TicketVO;
import com.liuxi.ops.security.SecurityUtils;
import com.liuxi.ops.service.AuthService;
import com.liuxi.ops.service.TicketService;
import lombok.RequiredArgsConstructor;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import javax.validation.Valid;
import java.util.List;

@RestController
@RequestMapping("/api/tickets")
@RequiredArgsConstructor
public class TicketController {

    private final TicketService ticketService;

    private final AuthService authService;

    @PostMapping
    @PreAuthorize("hasAuthority('ticket:create')")
    public Result<TicketVO> create(@Valid @RequestBody TicketCreateRequest request) {
        return Result.ok(ticketService.create(request, SecurityUtils.currentUserId()));
    }

    @GetMapping
    @PreAuthorize("hasAuthority('ticket:view')")
    public Result<PageResult<TicketVO>> page(@RequestParam(required = false) String status,
                                             @RequestParam(defaultValue = "1") long page,
                                             @RequestParam(defaultValue = "10") long size) {
        return Result.ok(ticketService.page(status, page, Math.min(size, 100)));
    }

    @GetMapping("/{id}")
    @PreAuthorize("hasAuthority('ticket:view')")
    public Result<TicketVO> detail(@PathVariable Long id) {
        return Result.ok(ticketService.detail(id));
    }

    @PostMapping("/{id}/claim")
    @PreAuthorize("hasAuthority('ticket:claim')")
    public Result<TicketVO> claim(@PathVariable Long id) {
        return Result.ok(ticketService.claim(id, SecurityUtils.currentUserId()));
    }

    @PostMapping("/{id}/actions")
    @PreAuthorize("hasAuthority('ticket:handle')")
    public Result<TicketVO> execute(@PathVariable Long id, @Valid @RequestBody TicketActionRequest request) {
        return Result.ok(ticketService.execute(id, request, SecurityUtils.currentUserId()));
    }

    @GetMapping("/{id}/logs")
    @PreAuthorize("hasAuthority('ticket:view')")
    public Result<List<TicketLog>> logs(@PathVariable Long id) {
        return Result.ok(authService.logs(id));
    }
}

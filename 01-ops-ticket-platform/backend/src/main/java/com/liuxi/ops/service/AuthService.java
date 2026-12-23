package com.liuxi.ops.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.liuxi.ops.common.BizException;
import com.liuxi.ops.domain.TicketAction;
import com.liuxi.ops.domain.TicketStatus;
import com.liuxi.ops.domain.entity.SysUser;
import com.liuxi.ops.domain.entity.Ticket;
import com.liuxi.ops.domain.entity.TicketLog;
import com.liuxi.ops.dto.LoginRequest;
import com.liuxi.ops.dto.LoginResponse;
import com.liuxi.ops.mapper.SysUserMapper;
import com.liuxi.ops.mapper.TicketLogMapper;
import com.liuxi.ops.security.JwtUtil;
import lombok.RequiredArgsConstructor;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

@Service
@RequiredArgsConstructor
public class AuthService {

    private final SysUserMapper userMapper;

    private final TicketLogMapper ticketLogMapper;

    private final PasswordEncoder passwordEncoder;

    private final JwtUtil jwtUtil;

    private final PermissionService permissionService;

    public LoginResponse login(LoginRequest request) {
        SysUser user = userMapper.selectOne(new LambdaQueryWrapper<SysUser>()
                .eq(SysUser::getUsername, request.getUsername()));
        if (user == null || !passwordEncoder.matches(request.getPassword(), user.getPassword())) {
            throw new BizException(401, "用户名或密码错误");
        }
        if (Boolean.FALSE.equals(user.getEnabled())) {
            throw BizException.forbidden("账号已被禁用");
        }
        Set<String> permissions = permissionService.getPermissionCodes(user.getId());
        Set<String> menus = permissionService.getMenuCodes(user.getId());
        String token = jwtUtil.generate(user.getId(), user.getUsername());
        return LoginResponse.builder()
                .token(token)
                .userId(user.getId())
                .username(user.getUsername())
                .nickname(user.getNickname())
                .permissions(permissions)
                .menus(new ArrayList<>(menus))
                .build();
    }

    /**
     * 查询某张工单的流转日志（按时间正序）。
     */
    public List<TicketLog> logs(Long ticketId) {
        return ticketLogMapper.selectList(new LambdaQueryWrapper<TicketLog>()
                .eq(TicketLog::getTicketId, ticketId)
                .orderByAsc(TicketLog::getId));
    }
}

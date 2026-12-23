package com.liuxi.ops.security;

import com.liuxi.ops.common.BizException;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;

public final class SecurityUtils {

    private SecurityUtils() {
    }

    public static Long currentUserId() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        if (authentication == null || !(authentication.getPrincipal() instanceof Long)) {
            throw new BizException(401, "未登录或登录已过期");
        }
        return (Long) authentication.getPrincipal();
    }
}

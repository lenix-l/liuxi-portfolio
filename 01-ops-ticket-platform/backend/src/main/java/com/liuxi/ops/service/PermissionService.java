package com.liuxi.ops.service;

import com.liuxi.ops.mapper.SysPermissionMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * 权限点服务：权限校验不再每次查库，改为读 Redis 缓存（miss 时回源三表关联查询并回填）。
 * 缓存 key: perm:user:{userId}，value 为逗号分隔的权限点编码。
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class PermissionService {

    public static final String KEY_PREFIX = "perm:user:";

    private final StringRedisTemplate redisTemplate;

    private final SysPermissionMapper permissionMapper;

    @Value("${app.permission.cache-ttl-minutes:30}")
    private long cacheTtlMinutes;

    public Set<String> getPermissionCodes(Long userId) {
        String key = KEY_PREFIX + userId;
        String cached = readCache(key);
        if (cached != null) {
            if (cached.isEmpty()) {
                return Collections.emptySet();
            }
            return new LinkedHashSet<>(Arrays.asList(cached.split(",")));
        }
        List<String> codes = permissionMapper.selectPermissionCodesByUserId(userId);
        Set<String> result = new LinkedHashSet<>(codes == null ? Collections.<String>emptyList() : codes);
        writeCache(key, String.join(",", result));
        return result;
    }

    public Set<String> getMenuCodes(Long userId) {
        List<String> menus = permissionMapper.selectMenuCodesByUserId(userId);
        return new LinkedHashSet<>(menus == null ? Collections.<String>emptyList() : menus);
    }

    /**
     * 角色/权限变更后主动失效缓存。
     */
    public void evict(Long userId) {
        try {
            redisTemplate.delete(KEY_PREFIX + userId);
        } catch (Exception e) {
            log.warn("evict permission cache failed, userId={}", userId, e);
        }
    }

    private String readCache(String key) {
        try {
            return redisTemplate.opsForValue().get(key);
        } catch (Exception e) {
            log.warn("read permission cache failed, fallback to db, key={}", key);
            return null;
        }
    }

    private void writeCache(String key, String value) {
        try {
            redisTemplate.opsForValue().set(key, value, Duration.ofMinutes(cacheTtlMinutes));
        } catch (Exception e) {
            log.warn("write permission cache failed, key={}", key);
        }
    }
}

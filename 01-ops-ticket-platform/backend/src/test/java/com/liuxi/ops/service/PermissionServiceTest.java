package com.liuxi.ops.service;

import com.liuxi.ops.mapper.SysPermissionMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.Duration;
import java.util.Arrays;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class PermissionServiceTest {

    @Mock
    private StringRedisTemplate redisTemplate;

    @Mock
    private ValueOperations<String, String> valueOperations;

    @Mock
    private SysPermissionMapper permissionMapper;

    @InjectMocks
    private PermissionService permissionService;

    @BeforeEach
    void setUp() {
        ReflectionTestUtils.setField(permissionService, "cacheTtlMinutes", 30L);
    }

    private void stubValueOperations() {
        when(redisTemplate.opsForValue()).thenReturn(valueOperations);
    }

    @Test
    @DisplayName("命中缓存时不查库")
    void cacheHitSkipsDatabase() {
        stubValueOperations();
        when(valueOperations.get("perm:user:2")).thenReturn("ticket:view,ticket:claim");

        Set<String> permissions = permissionService.getPermissionCodes(2L);

        assertEquals(2, permissions.size());
        assertTrue(permissions.contains("ticket:claim"));
        verify(permissionMapper, never()).selectPermissionCodesByUserId(2L);
    }

    @Test
    @DisplayName("缓存未命中时回源三表查询并写入缓存")
    void cacheMissLoadsFromDatabaseAndCaches() {
        stubValueOperations();
        when(valueOperations.get("perm:user:2")).thenReturn(null);
        when(permissionMapper.selectPermissionCodesByUserId(2L))
                .thenReturn(Arrays.asList("ticket:view", "ticket:claim", "menu:tickets"));

        Set<String> permissions = permissionService.getPermissionCodes(2L);

        assertEquals(3, permissions.size());
        verify(valueOperations, times(1))
                .set(eq("perm:user:2"), eq("ticket:view,ticket:claim,menu:tickets"), eq(Duration.ofMinutes(30)));
    }

    @Test
    @DisplayName("用户没有任何权限时缓存空串，避免每次请求都穿透到数据库")
    void emptyPermissionIsCachedAsEmptyString() {
        stubValueOperations();
        when(valueOperations.get("perm:user:9")).thenReturn(null);
        when(permissionMapper.selectPermissionCodesByUserId(9L)).thenReturn(Arrays.asList());

        Set<String> permissions = permissionService.getPermissionCodes(9L);

        assertTrue(permissions.isEmpty());
        verify(valueOperations).set(eq("perm:user:9"), eq(""), eq(Duration.ofMinutes(30)));
    }

    @Test
    @DisplayName("权限变更后删除缓存")
    void evictRemovesCacheKey() {
        permissionService.evict(2L);
        verify(redisTemplate).delete("perm:user:2");
    }
}

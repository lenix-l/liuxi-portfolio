package com.liuxi.order.service;

import com.liuxi.order.common.BizException;
import com.liuxi.order.domain.entity.Product;
import com.liuxi.order.mapper.ProductMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.test.util.ReflectionTestUtils;

import java.math.BigDecimal;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class StockServiceTest {

    @Mock
    private ProductMapper productMapper;

    @InjectMocks
    private StockService stockService;

    @BeforeEach
    void setUp() {
        ReflectionTestUtils.setField(stockService, "retryTimes", 3);
    }

    private Product product(int stock, int version) {
        return Product.builder().id(1L).name("机械键盘").price(new BigDecimal("299.00"))
                .stock(stock).version(version).build();
    }

    @Test
    @DisplayName("版本号冲突时重试，读到新版本后扣减成功")
    void retryAfterVersionConflict() {
        when(productMapper.selectById(1L)).thenReturn(product(100, 0), product(99, 1));
        when(productMapper.deductStock(1L, 2, 0)).thenReturn(0);
        when(productMapper.deductStock(1L, 2, 1)).thenReturn(1);

        stockService.deductWithRetry(1L, 2);

        verify(productMapper, times(2)).deductStock(eq(1L), eq(2), anyInt());
    }

    @Test
    @DisplayName("连续 3 次版本冲突后抛出 409，不会扣成负数")
    void failsAfterRetriesExhausted() {
        when(productMapper.selectById(1L)).thenReturn(product(100, 0));
        when(productMapper.deductStock(1L, 2, 0)).thenReturn(0);

        BizException ex = assertThrows(BizException.class, () -> stockService.deductWithRetry(1L, 2));

        assertEquals(409, ex.getCode());
        verify(productMapper, times(3)).deductStock(eq(1L), eq(2), anyInt());
    }

    @Test
    @DisplayName("库存不足直接拒绝，不执行更新")
    void rejectsWhenStockInsufficient() {
        when(productMapper.selectById(1L)).thenReturn(product(1, 0));

        BizException ex = assertThrows(BizException.class, () -> stockService.deductWithRetry(1L, 2));

        assertEquals(409, ex.getCode());
        verify(productMapper, never()).deductStock(eq(1L), eq(2), anyInt());
    }

    @Test
    @DisplayName("商品不存在返回 404")
    void rejectsWhenProductMissing() {
        when(productMapper.selectById(99L)).thenReturn(null);

        BizException ex = assertThrows(BizException.class, () -> stockService.deductWithRetry(99L, 1));

        assertEquals(404, ex.getCode());
    }
}

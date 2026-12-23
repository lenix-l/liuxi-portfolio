package com.liuxi.order.service;

import com.liuxi.order.common.BizException;
import com.liuxi.order.domain.OrderAction;
import com.liuxi.order.domain.OrderStatus;
import com.liuxi.order.domain.entity.Order;
import com.liuxi.order.domain.entity.OrderLog;
import com.liuxi.order.domain.entity.Product;
import com.liuxi.order.dto.CreateOrderRequest;
import com.liuxi.order.dto.OrderVO;
import com.liuxi.order.dto.PayCallbackRequest;
import com.liuxi.order.mapper.OrderLogMapper;
import com.liuxi.order.mapper.OrderMapper;
import com.liuxi.order.mapper.ProductMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.mockito.junit.jupiter.MockitoSettings;
import org.mockito.quality.Strictness;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.transaction.support.TransactionCallback;
import org.springframework.transaction.support.TransactionTemplate;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.LocalDateTime;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
@MockitoSettings(strictness = Strictness.LENIENT)
class OrderServiceTest {

    @Mock
    private OrderMapper orderMapper;

    @Mock
    private OrderLogMapper orderLogMapper;

    @Mock
    private ProductMapper productMapper;

    @Mock
    private StockService stockService;

    @Mock
    private StringRedisTemplate redisTemplate;

    @Mock
    private ValueOperations<String, String> valueOperations;

    @Mock
    private TransactionTemplate transactionTemplate;

    @InjectMocks
    private OrderService orderService;

    @BeforeEach
    void setUp() {
        ReflectionTestUtils.setField(orderService, "payIdempotentHours", 24L);
        when(redisTemplate.opsForValue()).thenReturn(valueOperations);
        // 让 TransactionTemplate 直接执行回调
        when(transactionTemplate.execute(any())).thenAnswer(invocation -> {
            TransactionCallback<?> callback = invocation.getArgument(0);
            return callback.doInTransaction(null);
        });
        // insert 时模拟数据库回填主键
        doAnswer(invocation -> {
            Order order = invocation.getArgument(0);
            if (order.getId() == null) {
                order.setId(100L);
            }
            return 1;
        }).when(orderMapper).insert(any(Order.class));
    }

    private Product product(int stock) {
        return Product.builder().id(1L).name("机械键盘").price(new BigDecimal("299.00"))
                .stock(stock).version(0).build();
    }

    private Order order(Long id, String orderNo, OrderStatus status, int version) {
        return Order.builder()
                .id(id)
                .orderNo(orderNo)
                .userId(10L)
                .productId(1L)
                .quantity(2)
                .amount(new BigDecimal("598.00"))
                .status(status.name())
                .version(version)
                .createdAt(LocalDateTime.now())
                .updatedAt(LocalDateTime.now())
                .build();
    }

    @Test
    @DisplayName("创建订单：先扣库存再落单，初始状态待支付、金额 = 单价 × 数量")
    void createOrderDeductsStockAndPersistsOrder() {
        when(productMapper.selectById(1L)).thenReturn(product(100));
        CreateOrderRequest request = new CreateOrderRequest();
        request.setUserId(10L);
        request.setProductId(1L);
        request.setQuantity(2);

        OrderVO vo = orderService.createOrder(request);

        assertEquals("PENDING_PAY", vo.getStatus());
        assertEquals(new BigDecimal("598.00"), vo.getAmount());
        verify(stockService).deductWithRetry(1L, 2);
        verify(orderMapper).insert(any(Order.class));
        verify(orderLogMapper).insert(any(OrderLog.class));
        verify(stockService, never()).restore(anyLong(), anyInt());
    }

    @Test
    @DisplayName("库存扣减失败时不落单、不写日志")
    void createOrderStopsWhenStockDeductFails() {
        when(productMapper.selectById(1L)).thenReturn(product(100));
        doThrow(BizException.conflict("库存不足")).when(stockService).deductWithRetry(1L, 2);
        CreateOrderRequest request = new CreateOrderRequest();
        request.setUserId(10L);
        request.setProductId(1L);
        request.setQuantity(2);

        assertThrows(BizException.class, () -> orderService.createOrder(request));

        verify(orderMapper, never()).insert(any(Order.class));
        verify(orderLogMapper, never()).insert(any(OrderLog.class));
    }

    @Test
    @DisplayName("落单异常时回补库存，避免库存泄漏")
    void createOrderRestoresStockWhenInsertFails() {
        when(productMapper.selectById(1L)).thenReturn(product(100));
        doThrow(new RuntimeException("db error")).when(orderMapper).insert(any(Order.class));
        CreateOrderRequest request = new CreateOrderRequest();
        request.setUserId(10L);
        request.setProductId(1L);
        request.setQuantity(2);

        assertThrows(RuntimeException.class, () -> orderService.createOrder(request));

        verify(stockService).restore(1L, 2);
    }

    @Test
    @DisplayName("支付回调首次通知：SETNX 成功，订单迁移为已支付")
    void payCallbackTransitionsToPaid() {
        Order pending = order(1L, "O20261201001", OrderStatus.PENDING_PAY, 0);
        Order paid = order(1L, "O20261201001", OrderStatus.PAID, 1);
        when(valueOperations.setIfAbsent(eq("pay:callback:O20261201001:T001"), eq("1"), eq(Duration.ofHours(24))))
                .thenReturn(true);
        when(orderMapper.selectOne(any())).thenReturn(pending);
        when(orderMapper.transit(eq(1L), eq(0), eq("PENDING_PAY"), eq("PAID"), any(LocalDateTime.class))).thenReturn(1);
        when(orderMapper.selectById(1L)).thenReturn(paid);

        PayCallbackRequest request = new PayCallbackRequest();
        request.setOrderNo("O20261201001");
        request.setTradeNo("T001");

        OrderVO vo = orderService.payCallback(request);

        assertEquals("PAID", vo.getStatus());
        ArgumentCaptor<OrderLog> captor = ArgumentCaptor.forClass(OrderLog.class);
        verify(orderLogMapper).insert(captor.capture());
        assertEquals("PAY", captor.getValue().getAction());
        verify(orderMapper, times(1)).transit(anyLong(), anyInt(), anyString(), anyString(), any(LocalDateTime.class));
    }

    @Test
    @DisplayName("重复支付回调：SETNX 失败直接返回当前订单，不重复迁移")
    void duplicatePayCallbackIsIdempotent() {
        Order paid = order(1L, "O20261201001", OrderStatus.PAID, 1);
        when(valueOperations.setIfAbsent(anyString(), eq("1"), any(Duration.class))).thenReturn(false);
        when(orderMapper.selectOne(any())).thenReturn(paid);

        PayCallbackRequest request = new PayCallbackRequest();
        request.setOrderNo("O20261201001");
        request.setTradeNo("T001");

        OrderVO vo = orderService.payCallback(request);

        assertEquals("PAID", vo.getStatus());
        verify(orderMapper, never()).transit(anyLong(), anyInt(), anyString(), anyString(), any(LocalDateTime.class));
        verify(orderLogMapper, never()).insert(any(OrderLog.class));
    }

    @Test
    @DisplayName("支付回调处理异常时释放幂等键，允许渠道重试")
    void payCallbackReleasesKeyOnFailure() {
        when(valueOperations.setIfAbsent(anyString(), eq("1"), any(Duration.class))).thenReturn(true);
        when(orderMapper.selectOne(any())).thenReturn(order(1L, "O20261201001", OrderStatus.PENDING_PAY, 0));
        when(orderMapper.transit(anyLong(), anyInt(), anyString(), anyString(), any(LocalDateTime.class)))
                .thenThrow(new RuntimeException("db down"));

        PayCallbackRequest request = new PayCallbackRequest();
        request.setOrderNo("O20261201001");
        request.setTradeNo("T001");

        assertThrows(RuntimeException.class, () -> orderService.payCallback(request));

        verify(redisTemplate).delete("pay:callback:O20261201001:T001");
    }

    @Test
    @DisplayName("取消订单：状态迁移为已取消并回补库存")
    void cancelReleasesStock() {
        Order pending = order(1L, "O20261201001", OrderStatus.PENDING_PAY, 0);
        Order cancelled = order(1L, "O20261201001", OrderStatus.CANCELLED, 1);
        when(orderMapper.selectOne(any())).thenReturn(pending);
        when(orderMapper.transit(eq(1L), eq(0), eq("PENDING_PAY"), eq("CANCELLED"), any(LocalDateTime.class))).thenReturn(1);
        when(orderMapper.selectById(1L)).thenReturn(cancelled);

        OrderVO vo = orderService.cancel("O20261201001");

        assertEquals("CANCELLED", vo.getStatus());
        verify(stockService, times(1)).restore(1L, 2);
    }

    @Test
    @DisplayName("已支付订单不允许取消，也不会回补库存")
    void cancelRejectedAfterPaid() {
        when(orderMapper.selectOne(any())).thenReturn(order(1L, "O20261201001", OrderStatus.PAID, 1));

        assertThrows(BizException.class, () -> orderService.cancel("O20261201001"));

        verify(stockService, never()).restore(anyLong(), anyInt());
        verify(orderMapper, never()).transit(anyLong(), anyInt(), anyString(), anyString(), any(LocalDateTime.class));
    }

    @Test
    @DisplayName("发货与确认收货按状态机依次流转")
    void shipAndConfirm() {
        when(orderMapper.selectOne(any()))
                .thenReturn(order(1L, "O20261201001", OrderStatus.PAID, 1))
                .thenReturn(order(1L, "O20261201001", OrderStatus.SHIPPED, 2));
        when(orderMapper.transit(eq(1L), eq(1), eq("PAID"), eq("SHIPPED"), any(LocalDateTime.class))).thenReturn(1);
        when(orderMapper.transit(eq(1L), eq(2), eq("SHIPPED"), eq("COMPLETED"), any(LocalDateTime.class))).thenReturn(1);
        when(orderMapper.selectById(1L))
                .thenReturn(order(1L, "O20261201001", OrderStatus.SHIPPED, 2))
                .thenReturn(order(1L, "O20261201001", OrderStatus.COMPLETED, 3));

        assertEquals("SHIPPED", orderService.ship("O20261201001").getStatus());
        assertEquals("COMPLETED", orderService.confirm("O20261201001").getStatus());
        verify(stockService, never()).restore(anyLong(), anyInt());
    }
}

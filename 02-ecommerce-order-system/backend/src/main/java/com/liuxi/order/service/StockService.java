package com.liuxi.order.service;

import com.liuxi.order.common.BizException;
import com.liuxi.order.domain.entity.Product;
import com.liuxi.order.mapper.ProductMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * 库存服务：扣减采用 version 乐观锁 + 有限重试，回补用于取消订单或建单失败补偿。
 * 注意：deductWithRetry 不开启事务，每次重试都能读到最新版本号，避免 RR 隔离级别下的快照读导致重试无效。
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class StockService {

    private final ProductMapper productMapper;

    @Value("${app.order.stock-retry-times:3}")
    private int retryTimes;

    public void deductWithRetry(Long productId, int quantity) {
        for (int attempt = 1; attempt <= retryTimes; attempt++) {
            Product product = productMapper.selectById(productId);
            if (product == null) {
                throw BizException.notFound("商品不存在");
            }
            if (product.getStock() < quantity) {
                throw BizException.conflict("库存不足，当前剩余 " + product.getStock());
            }
            int rows = productMapper.deductStock(productId, quantity, product.getVersion());
            if (rows == 1) {
                log.info("stock deducted, productId={}, quantity={}, attempt={}", productId, quantity, attempt);
                return;
            }
            log.info("stock deduct conflict, productId={}, version={}, attempt={}", productId, product.getVersion(), attempt);
        }
        throw BizException.conflict("库存扣减并发冲突，请重试");
    }

    public void restore(Long productId, int quantity) {
        int rows = productMapper.restoreStock(productId, quantity);
        if (rows != 1) {
            throw BizException.conflict("库存回补失败");
        }
        log.info("stock restored, productId={}, quantity={}", productId, quantity);
    }
}

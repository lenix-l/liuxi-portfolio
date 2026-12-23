package com.liuxi.order.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.liuxi.order.domain.entity.Order;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Update;

import java.time.LocalDateTime;

public interface OrderMapper extends BaseMapper<Order> {

    /**
     * 带版本号与前置状态校验的状态流转，避免并发下基于过期状态迁移。
     */
    @Update("UPDATE orders SET status = #{toStatus}, version = version + 1, updated_at = #{now}, "
            + "paid_at = CASE WHEN #{toStatus} = 'PAID' THEN #{now} ELSE paid_at END, "
            + "shipped_at = CASE WHEN #{toStatus} = 'SHIPPED' THEN #{now} ELSE shipped_at END, "
            + "finished_at = CASE WHEN #{toStatus} = 'COMPLETED' THEN #{now} ELSE finished_at END, "
            + "cancelled_at = CASE WHEN #{toStatus} = 'CANCELLED' THEN #{now} ELSE cancelled_at END "
            + "WHERE id = #{id} AND version = #{version} AND status = #{fromStatus}")
    int transit(@Param("id") Long id,
                @Param("version") Integer version,
                @Param("fromStatus") String fromStatus,
                @Param("toStatus") String toStatus,
                @Param("now") LocalDateTime now);
}

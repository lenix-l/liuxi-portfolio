package com.liuxi.order.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.liuxi.order.domain.entity.Product;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Update;

public interface ProductMapper extends BaseMapper<Product> {

    /**
     * 乐观锁扣减库存：版本号匹配且库存充足才更新，返回受影响行数。
     */
    @Update("UPDATE product SET stock = stock - #{quantity}, version = version + 1 "
            + "WHERE id = #{id} AND version = #{version} AND stock >= #{quantity}")
    int deductStock(@Param("id") Long id, @Param("quantity") Integer quantity, @Param("version") Integer version);

    /**
     * 回补库存：取消订单或建单失败补偿时调用。
     */
    @Update("UPDATE product SET stock = stock + #{quantity}, version = version + 1 WHERE id = #{id}")
    int restoreStock(@Param("id") Long id, @Param("quantity") Integer quantity);
}

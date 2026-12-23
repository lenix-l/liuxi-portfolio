package com.liuxi.ops.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.liuxi.ops.domain.entity.Ticket;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Update;

import java.time.LocalDateTime;

public interface TicketMapper extends BaseMapper<Ticket> {

    /**
     * 乐观锁领取：仅当版本号与状态均匹配时才更新成功，返回受影响行数。
     */
    @Update("UPDATE ops_ticket SET status = #{toStatus}, assignee_id = #{assigneeId}, "
            + "version = version + 1, accepted_at = #{now}, updated_at = #{now} "
            + "WHERE id = #{id} AND version = #{version} AND status = 'PENDING_ACCEPT'")
    int claim(@Param("id") Long id,
              @Param("assigneeId") Long assigneeId,
              @Param("version") Integer version,
              @Param("toStatus") String toStatus,
              @Param("now") LocalDateTime now);

    /**
     * 乐观锁状态流转：版本号匹配才更新，防止并发下基于过期状态做迁移。
     */
    @Update("UPDATE ops_ticket SET status = #{toStatus}, version = version + 1, updated_at = #{now}, "
            + "finished_at = CASE WHEN #{toStatus} IN ('CLOSED', 'REJECTED') THEN #{now} ELSE finished_at END "
            + "WHERE id = #{id} AND version = #{version}")
    int transition(@Param("id") Long id,
                   @Param("version") Integer version,
                   @Param("toStatus") String toStatus,
                   @Param("now") LocalDateTime now);

    /**
     * 转派：清空处理人并把工单退回待受理池。
     */
    @Update("UPDATE ops_ticket SET status = 'PENDING_ACCEPT', assignee_id = NULL, "
            + "version = version + 1, accepted_at = NULL, updated_at = #{now} "
            + "WHERE id = #{id} AND version = #{version} AND status = 'PROCESSING'")
    int transferBack(@Param("id") Long id, @Param("version") Integer version, @Param("now") LocalDateTime now);
}

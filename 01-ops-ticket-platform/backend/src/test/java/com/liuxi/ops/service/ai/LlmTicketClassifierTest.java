package com.liuxi.ops.service.ai;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class LlmTicketClassifierTest {

    private LlmTicketClassifier classifier() {
        // base-url 为空 -> 不发起远程调用，直接走规则兜底
        return new LlmTicketClassifier("", "", "test-model", 1000, new ObjectMapper());
    }

    @Test
    @DisplayName("未配置大模型时按关键词规则兜底分类")
    void ruleBasedFallback() {
        LlmTicketClassifier classifier = classifier();

        assertEquals("NETWORK", classifier.classify("核心交换机断网", "业务部反馈无法上网，DNS 解析失败").getCategory());
        assertEquals("HARDWARE", classifier.classify("服务器硬盘告警", "磁盘 SMART 报错，内存日志异常").getCategory());
        assertEquals("ACCOUNT", classifier.classify("新员工账号开通", "需要开通系统登录权限").getCategory());
        assertEquals("SOFTWARE", classifier.classify("订单服务接口 500", "发布新版本后接口报错").getCategory());
        assertEquals("OTHER", classifier.classify("会议室投影仪", "希望调整会议室布置").getCategory());
        assertEquals("RULE", classifier.classify("任意标题", "任意内容").getSource());
    }
}

package com.liuxi.ops.service.ai;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.client.RestTemplate;

import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 基于大模型的工单故障分类。
 * 调用 OpenAI 兼容的 Chat Completions 接口；接口超时、报错或未配置时降级为本地关键词规则，保证建单主链路不受影响。
 */
@Slf4j
@Service
public class LlmTicketClassifier implements AiTicketClassifier {

    private static final List<String> CATEGORIES = Arrays.asList("NETWORK", "HARDWARE", "SOFTWARE", "ACCOUNT", "OTHER");

    private static final Map<String, String> SUGGESTIONS = new LinkedHashMap<>();
    private static final Map<String, List<String>> KEYWORDS = new LinkedHashMap<>();

    static {
        SUGGESTIONS.put("NETWORK", "检查交换机/路由状态与链路连通性，确认 DNS 与网关配置，必要时切换备用链路");
        SUGGESTIONS.put("HARDWARE", "检查服务器电源、磁盘 SMART 信息与内存日志，保留现场后按备件流程更换");
        SUGGESTIONS.put("SOFTWARE", "收集应用日志与堆栈，确认最近发布版本，必要时按镜像 tag 回滚");
        SUGGESTIONS.put("ACCOUNT", "核实账号状态与角色权限，按最小权限原则重置密码或调整授权");
        SUGGESTIONS.put("OTHER", "补充现象、影响范围与复现步骤后由值班工程师进一步定位");

        KEYWORDS.put("NETWORK", Arrays.asList("网络", "断网", "延迟", "丢包", "dns", "vpn", "带宽", "无法上网", "ping"));
        KEYWORDS.put("HARDWARE", Arrays.asList("服务器", "硬盘", "内存", "电源", "蓝屏", "宕机", "风扇", "cpu", "磁盘", "无法开机"));
        KEYWORDS.put("SOFTWARE", Arrays.asList("报错", "异常", "崩溃", "接口", "500", "部署", "版本", "数据库", "服务不可用", "重启"));
        KEYWORDS.put("ACCOUNT", Arrays.asList("账号", "密码", "权限", "登录", "锁定", "重置", "开通", "授权"));
    }

    private static final String SYSTEM_PROMPT =
            "你是企业运维工单分类助手。请根据工单标题和描述判断故障分类，只能从 "
                    + "NETWORK(网络)、HARDWARE(硬件)、SOFTWARE(软件/应用)、ACCOUNT(账号权限)、OTHER(其他) 中选择一个，"
                    + "并给出一句话处理建议。只输出 JSON，不要输出其他内容："
                    + "{\"category\":\"...\",\"suggestion\":\"...\"}";

    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper;

    private final String baseUrl;
    private final String apiKey;
    private final String model;

    public LlmTicketClassifier(@Value("${app.ai.base-url:}") String baseUrl,
                               @Value("${app.ai.api-key:}") String apiKey,
                               @Value("${app.ai.model:qwen-plus}") String model,
                               @Value("${app.ai.timeout-ms:3000}") int timeoutMs,
                               ObjectMapper objectMapper) {
        this.baseUrl = baseUrl;
        this.apiKey = apiKey;
        this.model = model;
        this.objectMapper = objectMapper;
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(timeoutMs);
        factory.setReadTimeout(timeoutMs);
        this.restTemplate = new RestTemplate(factory);
    }

    @Override
    public Classification classify(String title, String content) {
        if (StringUtils.hasText(baseUrl)) {
            try {
                Classification result = callLlm(title, content);
                if (result != null) {
                    return result;
                }
            } catch (Exception e) {
                log.warn("LLM classify failed, fallback to rule-based: {}", e.getMessage());
            }
        }
        return ruleBased(title + " " + content);
    }

    private Classification callLlm(String title, String content) throws Exception {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        if (StringUtils.hasText(apiKey)) {
            headers.setBearerAuth(apiKey);
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("model", model);
        body.put("temperature", 0.2);
        Map<String, String> system = new LinkedHashMap<>();
        system.put("role", "system");
        system.put("content", SYSTEM_PROMPT);
        Map<String, String> user = new LinkedHashMap<>();
        user.put("role", "user");
        user.put("content", "标题：" + title + "\n描述：" + content);
        body.put("messages", Arrays.asList(system, user));

        String url = baseUrl.endsWith("/") ? baseUrl + "chat/completions" : baseUrl + "/chat/completions";
        String response = restTemplate.postForObject(url, new HttpEntity<>(body, headers), String.class);
        if (!StringUtils.hasText(response)) {
            return null;
        }
        JsonNode root = objectMapper.readTree(response);
        String text = root.path("choices").path(0).path("message").path("content").asText("");
        text = text.replace("```json", "").replace("```", "").trim();
        JsonNode parsed = objectMapper.readTree(text);
        String category = parsed.path("category").asText("OTHER").toUpperCase();
        if (!CATEGORIES.contains(category)) {
            category = "OTHER";
        }
        String suggestion = parsed.path("suggestion").asText(SUGGESTIONS.get(category));
        return new Classification(category, suggestion, "LLM");
    }

    private Classification ruleBased(String text) {
        String lower = text == null ? "" : text.toLowerCase();
        for (Map.Entry<String, List<String>> entry : KEYWORDS.entrySet()) {
            for (String keyword : entry.getValue()) {
                if (lower.contains(keyword)) {
                    return new Classification(entry.getKey(), SUGGESTIONS.get(entry.getKey()), "RULE");
                }
            }
        }
        return new Classification("OTHER", SUGGESTIONS.get("OTHER"), "RULE");
    }

    public List<String> getCategories() {
        return Collections.unmodifiableList(CATEGORIES);
    }
}

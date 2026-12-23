/**
 * 本地联调用的 LLM 模拟服务：实现 OpenAI Chat Completions 兼容接口，返回固定结构的故障分类结果。
 * 仅用于没有真实大模型 API Key 时跑通 docker compose，生产环境请把 AI_BASE_URL 指向真实模型服务。
 */
const http = require("http");

const RULES = [
  { category: "NETWORK", keywords: ["网络", "断网", "延迟", "dns", "vpn", "丢包", "上网"] },
  { category: "HARDWARE", keywords: ["服务器", "硬盘", "内存", "电源", "宕机", "磁盘", "蓝屏"] },
  { category: "SOFTWARE", keywords: ["报错", "接口", "500", "部署", "版本", "数据库", "崩溃"] },
  { category: "ACCOUNT", keywords: ["账号", "密码", "权限", "登录", "锁定", "重置"] },
];

const SUGGESTIONS = {
  NETWORK: "检查交换机/路由状态与链路连通性，确认 DNS 与网关配置，必要时切换备用链路",
  HARDWARE: "检查服务器电源、磁盘 SMART 信息与内存日志，保留现场后按备件流程更换",
  SOFTWARE: "收集应用日志与堆栈，确认最近发布版本，必要时按镜像 tag 回滚",
  ACCOUNT: "核实账号状态与角色权限，按最小权限原则重置密码或调整授权",
  OTHER: "补充现象、影响范围与复现步骤后由值班工程师进一步定位",
};

function classify(text) {
  const lower = text.toLowerCase();
  for (const rule of RULES) {
    if (rule.keywords.some((k) => lower.includes(k))) {
      return rule.category;
    }
  }
  return "OTHER";
}

const server = http.createServer((req, res) => {
  if (req.method === "GET" && req.url === "/health") {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ status: "UP" }));
    return;
  }
  if (req.method !== "POST" || !req.url.endsWith("/chat/completions")) {
    res.writeHead(404, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ error: "not found" }));
    return;
  }
  let raw = "";
  req.on("data", (chunk) => (raw += chunk));
  req.on("end", () => {
    let userText = "";
    try {
      const body = JSON.parse(raw);
      const userMsg = (body.messages || []).find((m) => m.role === "user");
      userText = userMsg ? userMsg.content : "";
    } catch (e) {
      // ignore malformed body
    }
    const category = classify(userText);
    const content = JSON.stringify({ category, suggestion: SUGGESTIONS[category] });
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(
      JSON.stringify({
        id: "mock-" + Date.now(),
        object: "chat.completion",
        model: "mock-classifier",
        choices: [{ index: 0, message: { role: "assistant", content }, finish_reason: "stop" }],
      })
    );
  });
});

const port = Number(process.env.PORT || 8090);
server.listen(port, "0.0.0.0", () => {
  console.log(`mock-ai listening on :${port}`);
});

# 面试演示：从回答回到原文，查不到依据时怎么办

> 对应招聘方原话：选一个实际问题，展示用户怎样从回答回到检索到的原始材料，以及查不到依据时系统怎么提示。
> 本文所有返回均为本仓库演示数据 + 抽取式兜底（未配置 `LLM_BASE_URL`）下的**真实运行输出**。

## 1. 选定的实际问题

新同事入职后问：「权限校验结果缓存 Redis 的 TTL 是多少？调整部门后多久生效？」
这是一个**必须核对原文**的问题：TTL 记错会导致权限变更生效时间判断错误，用户不能只看一句转述就相信。

系统要能回答三件事：

1. 答案出自哪份文档（`[1]` → 文档标题、文档库、原文片段 → 完整原文）；
2. 原文里具体写了什么（`GET /api/documents/{doc_id}` 返回正文）；
3. 知识库里**没有**依据时，明确说「没找到」，而不是拿弱相关文档硬凑一段。

## 2. 要求与实现对照

| 招聘方要求 | 系统行为 | 实现位置 |
| --- | --- | --- |
| 选一个实际问题 | 演示数据 `seed.py`：技术部 alice / 市场部 bob / 人事部 carol，3 个文档库 5 篇文档；问题用权限缓存 TTL 这一真实运维疑问 | `app/seed.py`、本文第 1 节 |
| 从回答回到原始材料 | 回答句末带 `[n]`，`sources[index-1]` 给出 `title`、`kb_name`、`snippet`（命中词附近的原文窗口）、`score`；再调 `GET /api/documents/{doc_id}?user_id=` 取完整原文，并校验文档所属文档库是否在用户授权范围内 | `app/agents/retrieval_agent.py` `_build_sources`、`app/services/retrieval.py` `make_snippet`、`app/api/routes.py` `get_document`、`app/schemas.py` `SourceItem` / `DocumentDetail` |
| 查不到依据时怎么提示 | 编排器按检索 Agent 的 `stop_reason` 短路拒答；引用校验 Agent 识别模型拒答前缀、缺少引用、越界引用并按情况重答或回退 | `app/agents/orchestrator.py`、`app/agents/citation_agent.py`、`app/services/llm.py`、`app/config.py` |

## 3. 三个演示场景（含真实返回）

前置：`python -m app.seed` 后启动 `uvicorn app.main:app --port 8000`。演示账号：`alice=1`（技术部）、`bob=2`（市场部）、`carol=3`（人事部，未授权任何文档库）。
不接前端也能演示：打开 `http://localhost:8000/docs`，在 `/api/qa/ask` 点 **Try it out** 直接发请求。

### 场景 A：有依据 —— 回答 → 来源片段 → 原文

```bash
curl -s -X POST http://localhost:8000/api/qa/ask -H "Content-Type: application/json" \
  -d '{"user_id":1,"question":"权限校验结果缓存 Redis 的 TTL 是多少"}'
```

```json
{
  "trace_id": "b0d6bb8671744fe6",
  "answer": "根据《权限缓存设计说明》[1]：权限校验结果缓存在 Redis，key 为 perm:user_kb:{userId}，TTL 600 秒；缓存未命中时回源查询用户部门与部门文档库授权关系并回填。角色或部门调整后需主动删除缓存。",
  "intent": "kb_query",
  "evidence_status": "supported",
  "tools": ["search_kb", "summarize"],
  "kb_ids": [1],
  "sources": [
    {
      "index": 1,
      "doc_id": 1,
      "kb_id": 1,
      "kb_name": "技术文档库",
      "title": "权限缓存设计说明",
      "snippet": "权限校验结果缓存在 Redis，key 为 perm:user_kb:{userId}，TTL 600 秒；缓…",
      "score": 0.3393
    }
  ],
  "verification": {
    "status": "passed",
    "answer_source": "extractive",
    "attempts": 0,
    "cited": [1],
    "invalid_citations": [],
    "checks": [
      {"name": "non_empty", "passed": true, "detail": "回答不能为空"},
      {"name": "citation_present", "passed": true, "detail": "回答至少包含一个 [n] 引用"},
      {"name": "citation_in_range", "passed": true, "detail": "引用编号必须落在 1..1"}
    ],
    "fallback_reason": ""
  },
  "agent_trace": [
    {"seq": 1, "sender": "orchestrator", "receiver": "intent_agent", "action": "classify", "detail": "user_id=1"},
    {"seq": 2, "sender": "intent_agent", "receiver": "orchestrator", "action": "classified", "detail": "kb_query"},
    {"seq": 3, "sender": "orchestrator", "receiver": "retrieval_agent", "action": "retrieve", "detail": "user_id=1 intent=kb_query"},
    {"seq": 4, "sender": "retrieval_agent", "receiver": "orchestrator", "action": "evidence", "detail": "kb=[1] tools=2 hits=1 stop=none"},
    {"seq": 5, "sender": "orchestrator", "receiver": "citation_agent", "action": "generate_verify", "detail": "hits=1"},
    {"seq": 6, "sender": "citation_agent", "receiver": "orchestrator", "action": "verified", "detail": "status=passed source=extractive attempts=0 cited=[1]"}
  ]
}
```

用户看到回答里的 `[1]`，对应 `sources` 中 `index=1`：文档名《权限缓存设计说明》、所属「技术文档库」、命中位置片段；`verification` 说明这条回答过了哪几项校验，`agent_trace` 是这次问答在三个 Agent 之间的完整往返。继续回溯原文：

```bash
curl -s "http://localhost:8000/api/documents/1?user_id=1"
```

```json
{
  "id": 1,
  "kb_id": 1,
  "kb_name": "技术文档库",
  "title": "权限缓存设计说明",
  "content": "权限校验结果缓存在 Redis，key 为 perm:user_kb:{userId}，TTL 600 秒；缓存未命中时回源查询用户部门与部门文档库授权关系并回填。角色或部门调整后需主动删除缓存。",
  "updated_at": "2026-12-27T03:24:57.784176"
}
```

原文访问也走权限：市场部 bob 请求同一篇文档会得到 `403 {"detail":"无权访问该文档"}`，不存在的文档返回 404。

### 场景 B：查不到依据 —— 明确说「没找到」，不硬凑

```bash
curl -s -X POST http://localhost:8000/api/qa/ask -H "Content-Type: application/json" \
  -d '{"user_id":1,"question":"公司的差旅报销标准是多少"}'
```

```json
{
  "trace_id": "51cd0a3ef0914ba6",
  "answer": "未在你有权限的文档库中找到相关内容，请补充文档或换个问法。",
  "intent": "kb_query",
  "evidence_status": "insufficient",
  "tools": ["search_kb", "summarize"],
  "kb_ids": [1],
  "sources": [],
  "verification": {
    "status": "skipped",
    "answer_source": "rule",
    "attempts": 0,
    "cited": [],
    "invalid_citations": [],
    "checks": [],
    "fallback_reason": ""
  },
  "agent_trace": [
    {"seq": 1, "sender": "orchestrator", "receiver": "intent_agent", "action": "classify", "detail": "user_id=1"},
    {"seq": 2, "sender": "intent_agent", "receiver": "orchestrator", "action": "classified", "detail": "kb_query"},
    {"seq": 3, "sender": "orchestrator", "receiver": "retrieval_agent", "action": "retrieve", "detail": "user_id=1 intent=kb_query"},
    {"seq": 4, "sender": "retrieval_agent", "receiver": "orchestrator", "action": "evidence", "detail": "kb=[1] tools=2 hits=0 stop=insufficient"}
  ]
}
```

检索 Agent 回报 `stop=insufficient` 后，编排器直接短路返回，**不调用引用校验 Agent、也不调用模型**（`agent_trace` 到第 4 条为止，`verification.status=skipped`），从机制上避免「没有依据还让模型自由发挥」。
注：alice 问市场部的问题「市场活动预算申请流程是什么」同样走这条分支 —— 检索只在 `kb_ids=[1]` 内进行，不会跨部门召回。

### 场景 C：没有文档库权限

```bash
curl -s -X POST http://localhost:8000/api/qa/ask -H "Content-Type: application/json" \
  -d '{"user_id":3,"question":"员工考勤制度怎么规定"}'
```

```json
{
  "trace_id": "9fc43126125d4a56",
  "answer": "你当前没有可访问的文档库权限，请联系管理员为你所在部门开通。",
  "intent": "kb_query",
  "evidence_status": "no_permission",
  "tools": [],
  "kb_ids": [],
  "sources": [],
  "verification": {"status": "skipped", "answer_source": "rule", "attempts": 0, "cited": [], "invalid_citations": [], "checks": [], "fallback_reason": ""},
  "agent_trace": [
    {"seq": 1, "sender": "orchestrator", "receiver": "intent_agent", "action": "classify", "detail": "user_id=3"},
    {"seq": 2, "sender": "intent_agent", "receiver": "orchestrator", "action": "classified", "detail": "kb_query"},
    {"seq": 3, "sender": "orchestrator", "receiver": "retrieval_agent", "action": "retrieve", "detail": "user_id=3 intent=kb_query"},
    {"seq": 4, "sender": "retrieval_agent", "receiver": "orchestrator", "action": "evidence", "detail": "kb=[] tools=0 hits=0 stop=no_permission"}
  ]
}
```

`tools=[]`、`kb_ids=[]`，权限过滤发生在检索之前，不会出现「先检索到再判断能不能看」的越权路径。

## 4. 多智能体结构：检索 Agent + 引用校验 Agent

```
POST /api/qa/ask
   │
   ▼
orchestrator（编排：路由 / 短路拒答 / 节点日志 / 响应汇总）
   │ classify ─────────────────▶ intent_agent
   │ ◀───────────── classified
   │ retrieve ─────────────────▶ retrieval_agent（权限过滤 + 工具收敛 + TF-IDF 检索 + 来源片段）
   │ ◀───────────── evidence（hits / sources / stop_reason）
   ├─ stop_reason = no_permission / insufficient ──▶ 直接返回兜底文案（不进入生成）
   │ generate_verify ──────────▶ citation_agent
   │                                 │ generate / revise ─▶ LLM（未配置则跳过）
   │                                 │ ◀ draft
   │                                 │ 自检：非空 → 有 [n] → 编号在 1..n（或带拒答前缀且无编号）
   │ ◀───────────── verified（status / cited / attempts）
   ▼
AskResponse：answer + sources + verification + agent_trace
```

| Agent | 职责 | 刻意不做的事 | 代码 |
| --- | --- | --- | --- |
| `intent_agent` | 规则判断知识库提问 / 闲聊，决定候选工具集 | 不调模型、不检索 | `app/agents/intent_agent.py` |
| `retrieval_agent`（检索 Agent） | 按部门过滤文档库与工具集、在授权范围内检索、按阈值过滤弱相关、生成带编号的 `sources`、给出 `stop_reason` | **不生成答案**；拿不到证据就停下 | `app/agents/retrieval_agent.py` |
| `citation_agent`（引用校验 Agent） | 用模型或抽取式产出带 `[n]` 的回答；逐项校验引用；不通过时带失败原因让模型重答；仍不通过回退抽取式 | **不碰权限与检索范围**，只认传进来的 `hits` | `app/agents/citation_agent.py` |
| `orchestrator` | 按消息调度三个 Agent、短路拒答、发四个节点日志、汇总响应 | 不写检索、不写答案 | `app/agents/orchestrator.py` |

协作方式：

- **消息总线** `MessageBus`（`app/agents/base.py`）：每次问答一个总线实例，消息带 `seq / sender / receiver / action / detail`，结构化日志写 `node=agent`（与 intent/tool_filter/retrieval/result 四个链路节点日志分开）。`payload`（如 hits）只在进程内传递，响应里只暴露 `agent_trace`。
- **注册表** `AgentRegistry`（`app/agents/registry.py`）：按名称注册与取用，新增 Agent 不影响其他节点；`GET /api/agents` 返回三个 Agent 的名称与职责。
- **修订循环**：`max_attempts` 默认 2。第一次回答缺 `[n]` 或引用越界 → 校验不通过，把具体原因（如「回答至少包含一个 [n] 引用」）作为修订提示要求重答；第二次仍不通过则回退抽取式，`verification.status=fallback`、`fallback_reason` 记录最后一次失败原因，回答仍以 `[1]` 可回溯。
- **为什么这么拆**：检索只对证据负责、校验只对引用负责，出问题时能定位到「没检到」还是「检到了但模型没好好引用」；前者不改写答案直接拒答，后者只能重答或降级，两条路径互不污染。

## 5. 接了真实模型后的校验规则

配置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 后，`citation_agent` 对每条模型回答执行校验（`app/agents/citation_agent.py` `_verify`）：

| 校验项 | 规则 | 不通过时 |
| --- | --- | --- |
| `non_empty` | 回答不能为空 | 重答；仍失败回退抽取式 |
| `citation_present` | 至少包含一个 `[n]` | 重答；仍失败回退抽取式 |
| `citation_in_range` | 所有编号落在 `1..sources 条数` | 重答；仍失败回退抽取式 |
| `abstain_prefix` | 以「未在知识库中找到足够依据」开头时必须不带编号 | 带编号的拒答视为不通过 |

`verification.status` 取值：`passed`（引用有效）/ `abstained`（模型按提示拒答，`evidence_status=insufficient`）/ `fallback`（模型未过校验，已回退抽取式）/ `skipped`（未进入生成阶段：无权限、无依据、闲聊）。
`verification.answer_source`：`llm` / `extractive` / `rule`。

`evidence_status` 取值：`supported` / `insufficient` / `no_permission` / `smalltalk`。

## 6. 阈值怎么来的

`RETRIEVAL_MIN_SCORE` 默认 `0.08`，在 `seed.py` 演示数据上实测标定：

| 问题（alice，技术文档库） | 最高得分 | 判定 |
| --- | --- | --- |
| 权限校验结果缓存 Redis 的 TTL 是多少 | 0.3566 | 有依据 |
| 权限缓存 TTL 是多少 | 0.2689 | 有依据 |
| 回滚怎么做 | 0.0956 | 有依据 |
| 发布流程（对市场部文档的噪音命中） | 0.0444 | 过滤 |
| 市场活动预算申请流程是什么（对技术文档的噪音命中） | 0.0239 | 过滤 |
| 公司的报销标准是多少 / 年假有几天 | 无命中 | 无依据 |

相关命中 ≥ 0.09、弱相关噪音 ≤ 0.05，阈值取中间值 `0.08`；换文档集或换成 embedding 检索后需要重新标定，可用环境变量覆盖。

## 7. 三分钟讲法

1. **问题**：权限缓存 TTL 这类问题答错会影响权限变更判断，所以回答必须能落到原文。
2. **多智能体分工 + 回溯链路**：编排器把问题先交给意图与检索 Agent，检索 Agent 只负责在授权文档库内找证据并整理 `sources`；再交给引用校验 Agent 生成带 `[n]` 的回答并核验引用。`回答 [1]` → `sources[0]`（标题、文档库、命中片段、得分）→ `GET /api/documents/1` 返回原文，原文接口同样受文档库权限约束，跨部门 403。
3. **无依据**：检索 Agent 用 `stop_reason` 在「无权限 / 无命中或低于阈值」时直接短路，不进入生成、不调模型，固定文案 + `evidence_status=insufficient`；进了模型也有校验：无 `[n]`、编号越界先重答，仍失败回退抽取式（`verification.status=fallback`），模型主动拒答标记 `abstained`。
4. **可审计**：响应带 `verification`（每项校验明细）与 `agent_trace`（三个 Agent 的消息往返），排障时能直接看出是哪一步没拿到证据、还是模型没按引用规则回答。
5. **诚实边界**：当前是 TF-IDF 词袋检索，同义改写召回弱；阈值在演示数据上标定；多智能体是职责拆分与消息编排，不是多个模型各说各话；多轮对话、文档切片与向量召回是下一步（`retriever.search` 接口可整体替换）。

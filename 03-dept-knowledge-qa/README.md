# 部门知识库问答系统

面向部门文档的检索增强问答系统：设计「用户—部门—文档库」三级权限映射，查询链路先过滤工具集再检索，避免模型越权调用；用 Redis 缓存用户部门关系加速权限校验；在意图识别、工具过滤、检索、结果返回四个节点埋入结构化日志便于排障。问答链路拆成「检索 Agent + 引用校验 Agent」的多智能体结构：两个 Agent 各管一段、经消息总线协作，响应带 `agent_trace` 与 `verification` 可逐条审计。回答带 `[n]` 引用编号，可沿 `sources` 与原文接口回到检索到的原始材料；无命中、弱相关或模型判定资料不足时统一按「无依据」提示，不硬凑答案。

## 核心设计

### 1. 三级权限映射

```
用户 user.dept_id ──> 部门 dept_kb_permission.kb_id ──> 文档库 knowledge_base（含开放工具集 tools）
```

- 用户只能访问自己所属部门被授权的文档库；
- 每个文档库声明自己开放的工具集（如 `search_kb,summarize`），工具过滤在检索之前完成，模型拿不到未授权文档库的工具；
- 权限结果缓存到 Redis：`perm:user_kb:{userId}`，TTL 600s；未命中回源数据库并回填；无权限也缓存空串，避免穿透；部门/角色调整后调用失效接口。

### 2. 多智能体结构：检索 Agent + 引用校验 Agent

```
POST /api/qa/ask
  │
  ▼
QAOrchestrator（编排：路由 / 短路拒答 / 四节点日志 / 汇总响应，不做检索也不写答案）
  │ classify ─────────────────▶ IntentAgent        意图识别（规则）
  │ ◀───────────── classified
  │ retrieve ─────────────────▶ RetrievalAgent     权限过滤 + 工具收敛 + TF-IDF 检索 + 来源片段 + stop_reason
  │ ◀───────────── evidence（hits / sources / stop_reason）
  ├─ stop_reason=no_permission / insufficient ──▶ 直接返回兜底文案（不进入生成）
  │ generate_verify ──────────▶ CitationAgent      生成带 [n] 的回答 + 引用核验 + 修订重答 / 回退抽取式
  │                                 │ generate / revise ─▶ LLM（未配置则跳过）
  │                                 │ ◀ draft
  │ ◀───────────── verified（status / cited / attempts）
  ▼
AskResponse：answer + sources + verification + agent_trace
```

| Agent | 职责 | 刻意不做的事 | 代码 |
| --- | --- | --- | --- |
| `intent_agent` | 判断知识库提问 / 闲聊，决定候选工具集 | 不调模型、不检索 | `app/agents/intent_agent.py` |
| `retrieval_agent`（检索 Agent） | 权限过滤文档库与工具集、授权范围内检索、按 `min_score` 过滤弱相关、生成带编号的 `sources`、给出 `stop_reason` | 不生成答案；拿不到证据就停下 | `app/agents/retrieval_agent.py` |
| `citation_agent`（引用校验 Agent） | 调模型或抽取式产出回答；逐项核验引用；不通过时带失败原因让模型重答；仍失败回退抽取式 | 不碰权限与检索范围，只认传入的 `hits` | `app/agents/citation_agent.py` |
| `orchestrator` | 调度三个 Agent、短路拒答、发节点日志、组装响应 | 不写检索、不写答案 | `app/agents/orchestrator.py` |

- **消息总线** `MessageBus`：每次问答一个实例，消息含 `seq / sender / receiver / action / detail`，同时写 `node=agent` 的结构化日志；`payload`（如 hits）只在进程内传递，响应里只暴露 `agent_trace`。
- **注册表** `AgentRegistry`：Agent 按名称注册取用，新增角色不影响其他节点；`GET /api/agents` 返回三个 Agent 的名称与职责。
- **修订循环**：`max_attempts` 默认 2。模型回答缺 `[n]` 或引用越界时，把具体失败原因作为修订提示重答；第二次仍不通过则回退带 `[1]` 的抽取式回答，`verification.status=fallback` 并记录 `fallback_reason`。

### 3. 查询链路与结构化日志

```
POST /api/qa/ask
  ├─ [intent]      意图识别：kb_query / smalltalk
  ├─ [tool_filter] 权限过滤文档库 + 收敛可用工具集
  ├─ [retrieval]   仅在有权限的 kb_ids 内做 TF-IDF 余弦检索（top_k=3）
  └─ [result]      生成回答并记录 latency_ms
```

四个节点统一输出 JSON 行日志（含 `trace_id`、`user_id`、`kb_ids`、`hit_count` 等字段），一次提问可用同一个 `trace_id` 串起全链路；同时写入 `qa_log` 表。Agent 之间的消息单独以 `node=agent` 输出（`seq`、`sender`、`receiver`、`action`、`detail`），可与四节点日志按 `trace_id` 关联，也便于单独统计多智能体往返。

### 4. 回答生成与引用校验

- 配置 `LLM_BASE_URL` 时由引用校验 Agent 调用 OpenAI 兼容的 Chat Completions 接口，严格以检索片段为上下文，提示词要求结论句末标注 `[n]`；未配置时直接用抽取式回答（`根据《文档标题》[1]：原文片段`）；
- 每条模型回答逐项核验：`non_empty` → `citation_present`（至少一个 `[n]`）→ `citation_in_range`（编号全部落在 `1..sources 条数`）；以「未在知识库中找到足够依据」开头则走 `abstain_prefix` 校验（不得带编号）；
- 不通过时带失败原因重答（最多 2 次）；调用异常或仍不通过则回退抽取式回答，回答始终可回溯到 `sources`；
- 校验明细写入响应 `verification`：`status`（`passed` / `abstained` / `fallback` / `skipped`）、`answer_source`（`llm` / `extractive` / `rule`）、`attempts`、`cited`、`invalid_citations`、`checks`、`fallback_reason`。

### 5. 回答可回溯：引用编号 → 来源片段 → 原文

```
answer 中的 [1] ──> sources[index=1] ──> GET /api/documents/{doc_id}?user_id=
                     title / kb_name      完整原文（校验文档库授权，跨部门 403）
                     snippet / score
```

- `sources` 按检索排名编号（`index` 从 1 开始），与回答里的 `[n]` 一一对应；
- 每个来源带 `kb_name`、`title`、`snippet`（命中词前后约 40 字的原文窗口，`retrieval.make_snippet` 生成）和 `score`，先看片段快速核对，再取原文；
- 原文接口复用同一套「用户—部门—文档库」权限，只返回用户有权限的文档库内的文档。

### 6. 无依据时的三层提示

| 情况 | 系统行为 | `evidence_status` |
| --- | --- | --- |
| 用户没有任何文档库权限 | 不检索，提示联系管理员开通 | `no_permission` |
| 检索无命中，或最高分低于 `RETRIEVAL_MIN_SCORE`（默认 0.08） | 编排器短路，不进入引用校验、不调用模型，返回固定文案「未在你有权限的文档库中找到相关内容，请补充文档或换个问法。」 | `insufficient` |
| 模型按提示词返回「未在知识库中找到足够依据」 | 原样返回（`verification.status=abstained`），不再当作有依据 | `insufficient` |
| 有命中且回答带有效 `[n]` | 正常作答，回答可回溯 | `supported` |

阈值 `RETRIEVAL_MIN_SCORE` 在演示数据上标定：相关命中得分 ≥ 0.09、无关噪音 ≤ 0.05，取中间值 0.08；换文档集或换成向量检索后需重新标定。完整演示脚本与真实返回见 [`docs/demo-scenario.md`](./docs/demo-scenario.md)。

## 目录结构

```
03-dept-knowledge-qa/
├── app/
│   ├── main.py              # FastAPI 入口
│   ├── config.py            # 环境变量配置
│   ├── database.py          # SQLAlchemy 引擎 / Session
│   ├── models.py            # 用户、部门、文档库、授权、文档、问答日志
│   ├── schemas.py           # Pydantic 模型
│   ├── seed.py              # 演示数据
│   ├── core/logging.py      # JSON 结构化日志（四节点 + Agent 消息）
│   ├── api/routes.py        # /api/qa/ask、/api/kbs、/api/documents/{doc_id}、/api/agents、权限缓存失效
│   ├── agents/              # 多智能体：消息总线、注册表、意图/检索/引用校验 Agent、编排器
│   │   ├── base.py          # AgentMessage / MessageBus / BaseAgent
│   │   ├── registry.py      # AgentRegistry（按名称注册取用）
│   │   ├── intent_agent.py  # 意图识别 Agent（规则）
│   │   ├── retrieval_agent.py   # 检索 Agent：权限过滤 + 检索 + sources + stop_reason
│   │   ├── citation_agent.py    # 引用校验 Agent：生成 + 核验 + 修订重答 / 回退抽取式
│   │   └── orchestrator.py  # QAOrchestrator：调度、短路拒答、日志、响应汇总
│   └── services/
│       ├── permission.py    # 三级权限 + Redis 缓存
│       ├── retrieval.py     # TF-IDF 检索与原文片段
│       ├── llm.py           # 大模型调用（generate / 抽取式降级 / 引用编号工具函数）
│       └── qa.py            # QAService 门面：调用编排器、写 qa_log、组装响应
├── docs/demo-scenario.md    # 面试演示：实际问题、回答回溯原文、无依据提示、多智能体轨迹
└── tests/                   # pytest：权限缓存、跨部门隔离、空结果、引用与原文接口、日志节点、接口
```

## 快速开始

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 初始化演示数据（SQLite，文件 knowledge_qa.db）
python -m app.seed

# 启动
uvicorn app.main:app --reload --port 8000
# 文档：http://localhost:8000/docs
```

演示账号：`alice`（技术部，技术文档库）、`bob`（市场部，市场资料库）、`carol`（人事部，未授权任何文档库）。

```bash
# 正常提问：命中技术文档库
curl -s -X POST http://localhost:8000/api/qa/ask -H "Content-Type: application/json" \
  -d '{"user_id":1,"question":"权限校验结果缓存 Redis 的 TTL 是多少"}'

# 跨部门提问：alice 问市场部的问题，sources 为空
curl -s -X POST http://localhost:8000/api/qa/ask -H "Content-Type: application/json" \
  -d '{"user_id":1,"question":"市场活动预算申请流程是什么"}'

# 查看已注册的 Agent 与职责
curl -s http://localhost:8000/api/agents

# 从 sources[].doc_id 回溯原文（校验文档库权限）
curl -s "http://localhost:8000/api/documents/1?user_id=1"
```

环境变量：`DATABASE_URL`（默认 SQLite，可换 MySQL/PostgreSQL）、`REDIS_URL`、`PERMISSION_CACHE_TTL`、`RETRIEVAL_TOP_K`、`RETRIEVAL_MIN_SCORE`（默认 0.08，低于该得分视为无依据）、`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。

面试演示（有依据 → 来源片段 → 原文、查不到依据、无权限三个场景及真实返回）：见 [`docs/demo-scenario.md`](./docs/demo-scenario.md)。

## 测试

```bash
pytest -q
```

- `tests/test_permission.py`：缓存未命中回源并回填、命中不查库、空权限缓存、未知用户、Redis 故障降级查库、工具按文档库过滤
- `tests/test_retrieval.py`：中英混合分词、相关度排序、kb 范围隔离、`min_score` 过滤弱相关、原文片段截取
- `tests/test_llm.py`：引用编号提取（去重、忽略越界）、无引用/越界引用回退抽取式、模型拒答文本处理、无命中固定文案
- `tests/test_agents.py`：注册表与消息总线、三 Agent 完整消息轨迹、抽取式校验报告、模型缺引用后修订重答、越界引用两轮失败回退、模型调用异常回退、模型拒答标记、无依据/无权限短路不进入引用校验、闲聊只跑意图 Agent
- `tests/test_qa.py`：本部门问答命中、回答带 `[1]` 且 `sources` 带 `index`/`kb_name`/`snippet`、跨部门隔离、无权限提示、空结果不短路权限、低于阈值按无依据处理、模型拒答标记 `insufficient`、闲聊、四节点日志、`qa_log` 落库
- `tests/test_api.py`：健康检查、问答接口（含 `evidence_status`、`verification`、`agent_trace`）、空问题校验、文档库列表只返回已授权项、原文接口（本人 200 / 跨部门 403 / 不存在 404）、`/api/agents` 列表

当前 55 个用例全部通过（`pytest -q`）。

## 简历口径说明

- 单次权限校验 120ms → 20ms：本仓库通过 Redis 缓存权限结果实现机制上的加速；具体耗时与文档数量、部署机器相关，请在自己的环境中压测后记录。
- 覆盖 3 个部门约 200 份文档、P95 400ms：仓库演示数据为 3 个部门各 1 个文档库；规模数据请按实际导入情况实测。
- 「查询结果为空」的文档路径配置错误排障：依赖四节点日志中的 `kb_ids` 与 `hit_count` 快速定位（例如文档挂错 kb 导致检索范围为 0 命中）。
- 多智能体：仓库把问答链路拆为检索 Agent 与引用校验 Agent，用消息总线 + 注册表 + 编排器协作，并用 `agent_trace` / `verification` 留痕；这是工程结构上的职责拆分与消息编排，不是训练或调度多个大模型，面试时按实际实现讲即可。

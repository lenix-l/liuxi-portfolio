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
| 从回答回到原始材料 | 回答句末带 `[n]`，`sources[index-1]` 给出 `title`、`kb_name`、`snippet`（命中词附近的原文窗口）、`score`；再调 `GET /api/documents/{doc_id}?user_id=` 取完整原文，并校验文档所属文档库是否在用户授权范围内 | `app/services/qa.py` `_build_sources`、`app/services/retrieval.py` `make_snippet`、`app/api/routes.py` `get_document`、`app/schemas.py` `SourceItem` / `DocumentDetail` |
| 查不到依据时怎么提示 | 三层兜底：无权限 / 检索无命中或低于阈值 / 模型判断资料不足 | `app/services/qa.py`、`app/services/llm.py`、`app/config.py` |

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
  "trace_id": "331522108e2642d8",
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
  ]
}
```

用户看到回答里的 `[1]`，对应 `sources` 中 `index=1`：文档名《权限缓存设计说明》、所属「技术文档库」、命中位置片段。继续回溯原文：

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
  "trace_id": "47724897d8044758",
  "answer": "未在你有权限的文档库中找到相关内容，请补充文档或换个问法。",
  "intent": "kb_query",
  "evidence_status": "insufficient",
  "tools": ["search_kb", "summarize"],
  "kb_ids": [1],
  "sources": []
}
```

此时**不调用模型**（`sources` 为空、`evidence_status=insufficient`、`hit_count=0` 写进结构化日志），从机制上避免「没有依据还让模型自由发挥」。
注：alice 问市场部的问题「市场活动预算申请流程是什么」同样走这条分支 —— 检索只在 `kb_ids=[1]` 内进行，不会跨部门召回。

### 场景 C：没有文档库权限

```bash
curl -s -X POST http://localhost:8000/api/qa/ask -H "Content-Type: application/json" \
  -d '{"user_id":3,"question":"员工考勤制度怎么规定"}'
```

```json
{
  "trace_id": "b9d2677649f14540",
  "answer": "你当前没有可访问的文档库权限，请联系管理员为你所在部门开通。",
  "intent": "kb_query",
  "evidence_status": "no_permission",
  "tools": [],
  "kb_ids": [],
  "sources": []
}
```

`tools=[]`、`kb_ids=[]`，权限过滤发生在检索之前，不会出现「先检索到再判断能不能看」的越权路径。

## 4. 接了真实模型后的约束

配置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 后，模型返回必须过两道校验（`app/services/llm.py`）：

1. **引用校验**：`SYSTEM_PROMPT` 要求每条结论句末标注资料编号（只能取 `[1]`…`[n]`）；`LLMClient.answer` 用 `has_valid_citations` 检查 —— 回答里一个 `[n]` 都没有，或出现越界编号（如只给了 2 条资料却引用 `[9]`），一律**丢弃模型输出，回退到带 `[1]` 的抽取式回答**。
2. **拒答识别**：提示词规定资料不足时只输出固定前缀 `未在知识库中找到足够依据`；该文本被原样采纳，`QAService` 检测到前缀就把 `evidence_status` 标为 `insufficient`，不再当作有依据。

`evidence_status` 取值：`supported`（有依据）/ `insufficient`（无命中、低于阈值或模型判定资料不足）/ `no_permission`（无文档库权限）/ `smalltalk`（闲聊）。

## 5. 阈值怎么来的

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

## 6. 三分钟讲法

1. **问题**：权限缓存 TTL 这类问题答错会影响权限变更判断，所以回答必须能落到原文。
2. **回溯链路**：`回答 [1]` → `sources[0]`（标题、文档库、命中片段、得分）→ `GET /api/documents/1` 返回原文；原文接口复用同一套「用户—部门—文档库」权限，跨部门 403。
3. **无依据**：无命中/低于阈值不调模型，固定文案 + `evidence_status=insufficient`；接了模型也要求带 `[n]`，无引用或越界引用自动回退抽取式；模型判断资料不足统一以固定前缀识别为 `insufficient`。
4. **诚实边界**：当前是 TF-IDF 词袋检索，同义改写召回弱；阈值在演示数据上标定；多轮对话、文档切片与向量召回是下一步（`retriever.search` 接口可整体替换）。

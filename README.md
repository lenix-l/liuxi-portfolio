# 项目经历代码实现（Java 后端 / 全栈）

本仓库按简历中的 5 段项目经历逐一实现，代码可编译、可运行、带单元测试，用于面试演示与二次开发。

> 说明：简历中的性能数字（并发压测、P95 延迟、工时下降比例等）依赖具体部署环境与团队统计口径，仓库中**不伪造压测报告**；每个项目的 README 末尾都有「与简历口径的对应说明」，写清楚哪些由代码机制保证、哪些需要在自己的环境中实测。

## 项目一览

| 目录 | 项目 | 技术栈 | 验证情况 |
| --- | --- | --- | --- |
| [`01-ops-ticket-platform`](./01-ops-ticket-platform) | 智能运维工单平台 | Spring Boot 2.7 + MyBatis-Plus + Spring Security + JWT + Redis + React 18 + TS + Vite + Docker Compose + GitHub Actions | 后端 `mvn test` 29 个用例通过；前端 `npm run build` 通过 |
| [`02-ecommerce-order-system`](./02-ecommerce-order-system) | 电商订单系统（后端） | Spring Boot 2.7 + MyBatis-Plus + Redis + JUnit 5 + GitHub Actions | `mvn test` 31 个用例通过 |
| [`03-dept-knowledge-qa`](./03-dept-knowledge-qa) | 部门知识库问答系统（多智能体 RAG） | FastAPI + SQLAlchemy + Redis + TF-IDF 检索 + 检索/引用校验双 Agent + 结构化日志 | `pytest` 55 个用例通过 |
| [`04-ai-dev-workflow`](./04-ai-dev-workflow) | AI 辅助研发流程改造 | Prompt 模板 + GitHub Actions + Python 闸门脚本 | `scripts/review_gate.py` 用样例验证通过 |
| [`05-zhixuanpian-ai-photo`](./05-zhixuanpian-ai-photo) | 智选片 · AI 摄影素材管理与智能选片平台 | React 18 + TypeScript + Vite + Web Worker + OffscreenCanvas + SSE | `npm run build`（tsc + vite）通过 |

## 各项目要点

### 01 智能运维工单平台
- 「用户—角色—权限」三表建模接口级权限，`@PreAuthorize` 校验权限点；JWT 无状态鉴权
- 权限点缓存 Redis（`perm:user:{userId}`，TTL 30 分钟），未命中回源并回填，Redis 异常自动降级查库
- 工单状态机（待受理 → 处理中 → 待验收 → 已关闭/已驳回）用迁移表集中约束
- 领取工单用 `version` 乐观锁 + 最多 3 次重试，保证并发下不重复分配；流转日志落表
- 建单时调用大模型做故障分类与处理建议，超时/未配置自动降级为关键词规则
- `docker compose up -d --build` 一键拉起 5 个服务：mysql / redis / backend / frontend / ai-mock

### 02 电商订单系统
- 订单状态机约束「待支付 → 已支付 → 已发货 → 已完成 / 已取消」
- 状态流转与库存回补在同一事务；库存扣减用乐观锁 + 重试，建单失败补偿回补库存
- 支付回调用 Redis `SETNX` 幂等防重，重复通知直接返回当前状态，异常时释放幂等键
- JUnit 5 参数化测试覆盖 4 条合法迁移、13 条非法迁移与 9 个服务层场景

### 03 部门知识库问答系统
- 「用户—部门—文档库」三级权限映射；先过滤文档库与工具集，再在授权范围内检索
- 权限结果 Redis 缓存（`perm:user_kb:{userId}`），无权限缓存空串避免穿透
- 意图识别 → 工具过滤 → 检索 → 结果返回四节点 JSON 结构化日志，按 `trace_id` 串联
- 多智能体结构：检索 Agent（权限过滤 + 授权范围内检索 + 来源片段 + `stop_reason`）与引用校验 Agent（生成 `[n]` 回答 + 引用核验 + 修订重答 / 回退抽取式）经消息总线 + 注册表 + 编排器协作，响应带 `agent_trace` 与 `verification`；`GET /api/agents` 列出三个 Agent
- 回答可回溯：回答句末带 `[n]`，`sources` 提供 `index` / `kb_name` / `title` / 原文片段 `snippet` / `score`，`GET /api/documents/{doc_id}` 按同一套权限返回完整原文（跨部门 403）
- 无依据兜底：无命中或得分低于 `RETRIEVAL_MIN_SCORE`（默认 0.08）由编排器直接短路；模型回答缺少 `[n]` 或编号越界先重答、仍失败回退抽取式；响应带 `evidence_status`（`supported` / `insufficient` / `no_permission` / `smalltalk`），演示见 `03-dept-knowledge-qa/docs/demo-scenario.md`

### 04 AI 辅助研发流程改造
- `prompts/code-review.md`：审查范围收敛到空指针、资源未关闭、异常吞噬三类问题，输出结构化 JSON
- `prompts/unit-test.md` + `checklist/acceptance.md`：AI 生成单测的模板与人工验收标准
- `scripts/review_gate.py`：存在 high 级别问题则阻断合并，模型不可用时降级为仅提示
- `.github/workflows/ai-review.yml`、`unit-test.yml`：PR 自动审查与手动触发生成单测

### 05 智选片（前端）
- Web Worker 解析 EXIF、校正方向、OffscreenCanvas 生成缩略图，主线程不卡顿
- 分片上传（5MB / 3 并发 / 重试 3 次）到 MinIO 兼容接口，失败降级单请求直传
- 虚拟滚动 + 懒加载图库；CLIP embedding 余弦相似度 0.92 阈值连拍去重
- 对话式选片：后端 Function Calling 优先，超时/失败本地规则解析兜底，筛选在本地执行
- SSE 进度流、模型不可用时本地规则打分降级；Docker 多阶段构建 + Nginx（静态资源长缓存、SSE 关闭缓冲）

## 本地环境要求

- JDK 8+（项目 01/02 为 Java 8 语法，兼容 Spring Boot 2.7）、Maven 3.9+
- Node.js 20+、npm 10+
- Python 3.11+（项目 03/04）
- 可选：Docker / Docker Compose（项目 01 一键启动）

## 接入真实数据库

本仓库默认使用本地演示凭据（MySQL `root123456`、Redis 无密码、项目 03 默认 SQLite）。上线或接入自有数据库前，请按 [DATABASE_SETUP.md](./DATABASE_SETUP.md) 配置最小权限账号、环境变量与初始化脚本，并替换演示用户与 `JWT_SECRET`。

## 目录约定

每个项目目录下都有自己的 `README.md`，包含设计说明、目录结构、启动方式、接口与测试说明，以及与该段简历经历的对应关系说明。

# AI 辅助研发流程改造

针对团队 Code Review 流于形式、单元测试依赖自测的问题，落地「AI Code Review 闸门 + AI 生成单测 + 人工验收标准」的轻量工程流程改造。

## 交付物

| 文件 | 作用 |
| --- | --- |
| `prompts/code-review.md` | Code Review Prompt 模板：把审查范围收敛到**空指针、资源未关闭、异常吞噬**三类高频问题，强制输出结构化 JSON 便于脚本判断是否阻断合并 |
| `prompts/unit-test.md` | 单测生成 Prompt 模板：要求「可独立运行、断言对应可解释业务规则」，禁止生成无意义断言 |
| `checklist/acceptance.md` | 人工验收清单：AI 生成单测的验收标准、误报标记方法、迭代节奏 |
| `scripts/review_gate.py` | 解析模型返回的 JSON，决定通过 / 阻断，并把结果写入 GitHub Actions 的 Step Summary |
| `.github/workflows/ai-review.yml` | PR 触发：收集 diff → 调用模型 → 运行 review_gate → 阻断或放行 |
| `.github/workflows/unit-test.yml` | 单测生成示例工作流：手动触发，为指定模块生成初始单测并开 PR 供人工复核 |

## 流程设计

```
PR 提交
  │
  ├─ 1. 提取变更 diff（仅 Java 源码，截断到 12k 字符）
  ├─ 2. 用 prompts/code-review.md 组装 Prompt，调用 OpenAI 兼容模型
  ├─ 3. scripts/review_gate.py 解析 JSON：
  │       ├─ 命中三类问题中 severity=high 的条目 → 阻断合并（exit 1）
  │       ├─ 其余条目 → 写入 Step Summary 作为评审提示
  │       └─ 模型不可用 → 降级为「仅提示不阻断」，避免拖垮交付
  └─ 4. 人工标记误报，按周迭代 Prompt（目标：误报率 40% → 15%）
```

## 三类审查问题

1. **空指针（NPE）**：可能为 null 的返回值直接解引用、未判空的参数、Optional 误用。
2. **资源未关闭**：流 / 连接 / 文件句柄未使用 try-with-resources 或未在 finally 关闭。
3. **异常吞噬**：空 catch 块、只打印不处理、捕获后丢失原始异常信息。

## 人工验收标准（单测）

- 每个用例可独立运行，不依赖执行顺序与外部环境；
- 断言必须对应一条可解释的业务规则（例如「取消订单必须回补库存」），禁止 `assertNotNull` 凑数；
- AI 生成用例需人工复核，删除或重写无意义用例（历史经验约 30%）；
- 发现错误断言时记录到 `checklist/acceptance.md` 的复盘表，用于迭代 Prompt。

## 使用方式

1. 在仓库 Settings → Secrets 配置 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`（兼容 OpenAI Chat Completions 协议）；
2. 将 `prompts/`、`scripts/`、`.github/workflows/` 复制到目标仓库；
3. 打开一个 PR 即可触发 AI Review 闸门；`workflow_dispatch` 可手动触发单测生成；
4. 每周导出误报标记，更新 `prompts/code-review.md` 中的「误报排除规则」。

## 本地验证

```bash
# 用样例 JSON 验证闸门判断逻辑（无需模型密钥）
python scripts/review_gate.py --input examples/review-sample.json --summary /tmp/summary.md
```

## 与简历口径的对应说明

- 「运行 6 周三类问题下降约 70%、误报率 40% → 15%、每周工时 5.5h → 3h」是团队运行期的统计结果，仓库中不伪造数据；`scripts/review_gate.py` 会在 Step Summary 中输出本次命中的问题分布，便于持续统计。
- 仓库提供的是可复用的模板、脚本与工作流骨架，接入真实模型需要配置自己的 API Key。

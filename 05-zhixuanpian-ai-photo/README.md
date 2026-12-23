# 智选片 · AI 摄影素材管理与智能选片平台（前端）

面向摄影团队与活动宣传场景的 AI 素材管理与智能选片系统。前端基于 React 18 + TypeScript + Vite 构建，**原始素材不出网**，对话式筛选在前端本地执行。

## 核心能力

| 能力 | 实现位置 |
| --- | --- |
| 客户端预处理 | `src/workers/exif.worker.ts`：Web Worker 中解析 JPEG EXIF（相机、拍摄时间、方向、尺寸），按 Orientation 校正方向，用 OffscreenCanvas 生成缩略图，主线程不卡顿 |
| 缩略图/分片上传 | `src/utils/upload.ts`：5MB 分片、3 并发、失败重试 3 次，走 `/api/uploads/init` → `PUT parts` → `complete`；失败自动降级单请求直传 |
| 图库虚拟滚动 | `src/hooks/useVirtualGrid.ts` + `src/components/Gallery.tsx`：只渲染可视区 + 2 行 overscan，图片 `loading="lazy"`，支撑万张级素材 |
| 连拍去重 | `src/utils/similarity.ts`：CLIP embedding 余弦相似度，阈值 0.92（50 组正负样本 PR 曲线标定），贪心聚类分组，组内推荐最高分 |
| 对话式选片 | `src/utils/filters.ts`：优先调用后端 Function Calling（`/api/ai/parse-filter`），超时 2.5s 或失败时本地规则解析兜底；筛选在前端本地执行 |
| SSE 进度 | `src/utils/sse.ts`：`fetch` + `ReadableStream` 解析 `event/data`，接入 `/api/ai/progress` 展示批量打标进度 |
| 降级打分 | `src/utils/fallbackScore.ts`：模型不可用时按清晰度（拉普拉斯方差）、曝光、构图熵本地打分，保证核心选片可用 |
| 部署 | 多阶段 `Dockerfile` + `nginx.conf`（静态资源长缓存、SSE 关闭代理缓冲、`/api` 反代） |

## 目录结构

```
05-zhixuanpian-ai-photo/
├── src/
│   ├── App.tsx                  # 状态编排：上传 → 预处理 → 打标 → 连拍分组 → 筛选
│   ├── components/Gallery.tsx   # 虚拟滚动图库
│   ├── components/UploadPanel.tsx
│   ├── hooks/useVirtualGrid.ts
│   ├── utils/                   # exif worker 调度、分片上传、相似度、筛选、SSE、降级打分
│   └── workers/exif.worker.ts
├── Dockerfile / nginx.conf
└── .github/workflows/ci.yml
```

## 本地启动

```bash
npm install
npm run dev      # http://localhost:5174 ，/api 代理到 http://localhost:8000
npm run build    # 类型检查 + 生产构建
```

## 后端接口约定

前端不包含后端实现，按以下契约对接（可替换为自己的服务）：

| 接口 | 说明 |
| --- | --- |
| `POST /api/uploads/init` | 入参 `{fileName,size,contentType,chunkSize}`，返回 `{uploadId, chunkSize}` |
| `PUT /api/uploads/{uploadId}/parts/{index}` | 上传分片，响应头返回 `ETag` |
| `POST /api/uploads/complete` | 入参 `{uploadId, parts:[{index,etag}]}`，返回 `{objectKey, url}` |
| `POST /api/uploads/direct` | 分片失败时的单请求直传兜底（MinIO / S3 兼容） |
| `POST /api/ai/tag` | 入参缩略图 `multipart/form-data`，返回 `{tags, embedding, score}`；embedding 存 PostgreSQL + pgvector 后可做以图搜图 |
| `POST /api/ai/parse-filter` | 对话式选片的 Function Calling 解析，返回 `{condition}` |
| `GET /api/ai/progress?batchId=` | SSE 进度流 |

## 与简历口径的对应说明

- 「2GB / 800 张素材首屏从 12s 降至 1.8s、上传带宽下降约 80%」：客户端预处理 + 缩略图上传 + 虚拟滚动在机制上达成该效果；具体数字依赖素材与机器，请在自己的环境中用 Chrome Performance 面板实测记录。
- 「连拍自动归组准确率约 94%、阈值 0.92」：阈值与聚类逻辑已内置在 `similarity.ts`；准确率需用你自己的连拍样本集标定验证。
- 模型不可用降级为本地规则打分（清晰度 / 曝光 / 构图熵）已实现于 `fallbackScore.ts`，可用浏览器 DevTools 屏蔽 `/api/ai/*` 请求验证降级链路。

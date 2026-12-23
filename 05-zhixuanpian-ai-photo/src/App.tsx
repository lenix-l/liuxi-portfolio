import { useCallback, useEffect, useMemo, useState } from "react";
import Gallery from "./components/Gallery";
import UploadPanel from "./components/UploadPanel";
import type { FilterCondition, PhotoItem, UploadProgress } from "./types";
import { scorePhotoUrl } from "./utils/fallbackScore";
import { applyFilter, parseFilterWithFallback } from "./utils/filters";
import { processImages } from "./utils/processor";
import { groupBurstPhotos } from "./utils/similarity";
import { subscribeProgress } from "./utils/sse";
import { uploadWithFallback } from "./utils/upload";

interface TagResponse {
  tags?: string[];
  embedding?: number[];
  score?: number;
}

export default function App() {
  const [photos, setPhotos] = useState<PhotoItem[]>([]);
  const [progress, setProgress] = useState<Record<string, UploadProgress>>({});
  const [batchMessage, setBatchMessage] = useState("");
  const [command, setCommand] = useState("");
  const [condition, setCondition] = useState<FilterCondition | null>(null);
  const [filterSource, setFilterSource] = useState<"llm" | "local" | null>(null);
  const [onlyPicked, setOnlyPicked] = useState(false);
  const [error, setError] = useState("");

  const patchPhoto = useCallback((id: string, patch: Partial<PhotoItem>) => {
    setPhotos((prev) => prev.map((p) => (p.id === id ? { ...p, ...patch } : p)));
  }, []);

  const uploadAndTag = useCallback(
    async (photoId: string, blob: Blob, fileName: string, thumbnailUrl: string) => {
      patchPhoto(photoId, { thumbnailBlob: blob });
      try {
        await uploadWithFallback(photoId, blob, `${fileName}.thumb.jpg`, {
          onProgress: (p) => setProgress((prev) => ({ ...prev, [photoId]: p })),
        });
      } catch (err) {
        setProgress((prev) => ({
          ...prev,
          [photoId]: {
            photoId,
            uploadedChunks: 0,
            totalChunks: 1,
            percent: 0,
            status: "error",
            message: err instanceof Error ? err.message : "上传失败",
          },
        }));
      }
      // AI 打标：模型不可用时降级为本地规则打分
      try {
        const form = new FormData();
        form.append("file", blob, `${fileName}.thumb.jpg`);
        const resp = await fetch("/api/ai/tag", { method: "POST", body: form });
        if (!resp.ok) throw new Error(`打标接口返回 ${resp.status}`);
        const data = (await resp.json()) as TagResponse;
        patchPhoto(photoId, {
          tags: data.tags ?? [],
          embedding: data.embedding,
          score: data.score,
        });
      } catch {
        try {
          const breakdown = await scorePhotoUrl(thumbnailUrl);
          patchPhoto(photoId, { tags: ["本地打分"], score: breakdown.total });
        } catch {
          patchPhoto(photoId, { tags: ["降级"], score: 60 });
        }
      }
    },
    [patchPhoto]
  );

  const handleFiles = useCallback(
    async (fileList: FileList) => {
      setError("");
      const jobs = Array.from(fileList).map((file, index) => ({
        id: `${Date.now()}-${index}-${file.name}`,
        file,
      }));
      const pending: PhotoItem[] = jobs.map(({ id, file }) => ({
        id,
        fileName: file.name,
        size: file.size,
        previewUrl: URL.createObjectURL(file),
        status: "processing",
        tags: [],
      }));
      setPhotos((prev) => [...prev, ...pending]);

      const batchId = `${Date.now()}`;
      const controller = new AbortController();
      subscribeProgress(
        `/api/ai/progress?batchId=${batchId}`,
        (event) => {
          try {
            const payload = JSON.parse(event.data) as { message?: string; done?: number; total?: number };
            if (payload.message) setBatchMessage(payload.message);
            else if (typeof payload.done === "number") setBatchMessage(`AI 分析进度：${payload.done}/${payload.total}`);
          } catch {
            setBatchMessage(event.data);
          }
        },
        controller.signal
      )
        .then(() => setBatchMessage("AI 分析完成"))
        .catch(() => {
          // SSE 不可用时不影响主流程
        });

      await processImages(jobs, 512, 2, (result) => {
        const original = pending.find((p) => p.id === result.id);
        if (result.error || !result.thumbnail) {
          patchPhoto(result.id, { status: "error", error: result.error ?? "预处理失败" });
          return;
        }
        const thumbnailUrl = URL.createObjectURL(result.thumbnail);
        if (original?.previewUrl) URL.revokeObjectURL(original.previewUrl);
        patchPhoto(result.id, {
          status: "ready",
          previewUrl: thumbnailUrl,
          thumbnailBlob: result.thumbnail,
          exif: result.exif,
          width: result.width,
          height: result.height,
        });
        void uploadAndTag(result.id, result.thumbnail, original?.fileName ?? result.id, thumbnailUrl);
      });
      controller.abort();
    },
    [patchPhoto, uploadAndTag]
  );

  // 基于 embedding 的连拍分组（阈值 0.92）
  useEffect(() => {
    const ready = photos.filter((p) => p.status === "ready");
    if (ready.length === 0) return;
    const assignment = groupBurstPhotos(ready.map((p) => ({ id: p.id, embedding: p.embedding })));
    setPhotos((prev) =>
      prev.map((p) => {
        const group = assignment[p.id];
        return group === p.burstGroup ? p : { ...p, burstGroup: group };
      })
    );
  }, [photos]);

  const runCommand = useCallback(async () => {
    if (!command.trim()) {
      setCondition(null);
      setFilterSource(null);
      return;
    }
    setError("");
    const result = await parseFilterWithFallback(command);
    setCondition(result.condition);
    setFilterSource(result.source);
  }, [command]);

  const togglePick = useCallback((id: string) => {
    setPhotos((prev) => prev.map((p) => (p.id === id ? { ...p, picked: !p.picked } : p)));
  }, []);

  const visiblePhotos = useMemo(() => {
    let list = photos;
    if (onlyPicked) list = list.filter((p) => p.picked);
    if (condition) list = applyFilter(list, condition);
    return list;
  }, [photos, condition, onlyPicked]);

  const readyCount = photos.filter((p) => p.status === "ready").length;
  const pickedCount = photos.filter((p) => p.picked).length;

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>智选片</h1>
          <p className="muted small">AI 摄影素材管理与智能选片 · 本地优先，原始素材不出网</p>
        </div>
        <div className="stats">
          <span>素材 {photos.length}</span>
          <span>已就绪 {readyCount}</span>
          <span>入选 {pickedCount}</span>
        </div>
      </header>

      <UploadPanel
        onFiles={(files) => void handleFiles(files)}
        progress={progress}
        batchMessage={batchMessage}
        totalCount={photos.length}
        readyCount={readyCount}
      />

      <section className="card command-bar">
        <input
          value={command}
          onChange={(e) => setCommand(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void runCommand();
          }}
          placeholder="用一句话选片，例如：选出下午拍的横构图人像，连拍只保留最好的一张"
        />
        <button onClick={() => void runCommand()}>解析并筛选</button>
        <button
          className="ghost"
          onClick={() => {
            setCommand("");
            setCondition(null);
            setFilterSource(null);
            setOnlyPicked(false);
          }}
        >
          重置
        </button>
        <label className="checkbox">
          <input type="checkbox" checked={onlyPicked} onChange={(e) => setOnlyPicked(e.target.checked)} />
          只看入选
        </label>
      </section>

      {filterSource && condition && (
        <div className="filter-tip">
          筛选条件（{filterSource === "llm" ? "模型解析" : "本地规则兜底"}）：
          <code>{JSON.stringify(condition)}</code>
        </div>
      )}
      {error && <div className="error">{error}</div>}

      <Gallery photos={visiblePhotos} onTogglePick={togglePick} />
    </div>
  );
}

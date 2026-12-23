/**
 * 分片上传：初始化分片任务 → 并发上传分片（失败重试）→ 合并完成。
 * 服务端（MinIO / S3 兼容接口）约定：
 *   POST /api/uploads/init        {fileName,size,contentType,chunkSize} -> {uploadId, chunkSize}
 *   PUT  /api/uploads/{uploadId}/parts/{index}  分片二进制（返回 ETag）
 *   POST /api/uploads/complete   {uploadId, parts:[{index, etag}]} -> {objectKey, url}
 */
import type { UploadProgress } from "../types";

export interface UploadOptions {
  chunkSize?: number;
  concurrency?: number;
  maxRetries?: number;
  onProgress?: (progress: UploadProgress) => void;
  signal?: AbortSignal;
}

const DEFAULT_CHUNK_SIZE = 5 * 1024 * 1024;
const DEFAULT_CONCURRENCY = 3;

interface InitResponse {
  uploadId: string;
  chunkSize?: number;
}

async function parseJson<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    throw new Error(`上传接口返回 ${resp.status}`);
  }
  return (await resp.json()) as T;
}

async function putPart(
  uploadId: string,
  index: number,
  blob: Blob,
  maxRetries: number,
  signal?: AbortSignal
): Promise<{ index: number; etag: string }> {
  let lastError: unknown;
  for (let attempt = 1; attempt <= maxRetries; attempt++) {
    try {
      const resp = await fetch(`/api/uploads/${encodeURIComponent(uploadId)}/parts/${index}`, {
        method: "PUT",
        body: blob,
        signal,
      });
      if (!resp.ok) throw new Error(`分片 ${index} 上传失败（${resp.status}）`);
      const etag = resp.headers.get("ETag") ?? `${index}-${blob.size}`;
      return { index, etag };
    } catch (err) {
      lastError = err;
      if (signal?.aborted) break;
      await new Promise((resolve) => setTimeout(resolve, 300 * attempt));
    }
  }
  throw lastError instanceof Error ? lastError : new Error(`分片 ${index} 上传失败`);
}

export async function uploadInChunks(
  photoId: string,
  file: Blob,
  fileName: string,
  options: UploadOptions = {}
): Promise<{ objectKey: string; url: string }> {
  const {
    concurrency = DEFAULT_CONCURRENCY,
    maxRetries = 3,
    onProgress,
    signal,
  } = options;

  const initResp = await fetch("/api/uploads/init", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      fileName,
      size: file.size,
      contentType: file.type || "application/octet-stream",
      chunkSize: options.chunkSize ?? DEFAULT_CHUNK_SIZE,
    }),
    signal,
  });
  const init = await parseJson<InitResponse>(initResp);
  const chunkSize = init.chunkSize ?? options.chunkSize ?? DEFAULT_CHUNK_SIZE;
  const totalChunks = Math.max(1, Math.ceil(file.size / chunkSize));
  const parts: { index: number; etag: string }[] = new Array(totalChunks);
  let uploaded = 0;

  onProgress?.({
    photoId,
    uploadedChunks: 0,
    totalChunks,
    percent: 0,
    status: "uploading",
  });

  let nextIndex = 0;
  const worker = async () => {
    while (nextIndex < totalChunks) {
      const index = nextIndex++;
      const start = index * chunkSize;
      const blob = file.slice(start, Math.min(file.size, start + chunkSize));
      const part = await putPart(init.uploadId, index, blob, maxRetries, signal);
      parts[index] = part;
      uploaded += 1;
      onProgress?.({
        photoId,
        uploadedChunks: uploaded,
        totalChunks,
        percent: Math.round((uploaded / totalChunks) * 100),
        status: "uploading",
      });
    }
  };
  await Promise.all(Array.from({ length: Math.min(concurrency, totalChunks) }, () => worker()));

  const completeResp = await fetch("/api/uploads/complete", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ uploadId: init.uploadId, parts }),
    signal,
  });
  const completed = await parseJson<{ objectKey: string; url: string }>(completeResp);
  onProgress?.({
    photoId,
    uploadedChunks: totalChunks,
    totalChunks,
    percent: 100,
    status: "done",
  });
  return completed;
}

/**
 * 带降级的上传：分片上传失败时退回单请求直传，保证核心选片流程可用。
 */
export async function uploadWithFallback(
  photoId: string,
  file: Blob,
  fileName: string,
  options: UploadOptions = {}
): Promise<{ objectKey: string; url: string }> {
  try {
    return await uploadInChunks(photoId, file, fileName, options);
  } catch (err) {
    if (options.signal?.aborted) throw err;
    options.onProgress?.({
      photoId,
      uploadedChunks: 0,
      totalChunks: 1,
      percent: 0,
      status: "fallback",
      message: "分片上传失败，已切换单请求直传",
    });
    const form = new FormData();
    form.append("file", file, fileName);
    const resp = await fetch("/api/uploads/direct", { method: "POST", body: form, signal: options.signal });
    const result = await parseJson<{ objectKey: string; url: string }>(resp);
    options.onProgress?.({
      photoId,
      uploadedChunks: 1,
      totalChunks: 1,
      percent: 100,
      status: "done",
    });
    return result;
  }
}

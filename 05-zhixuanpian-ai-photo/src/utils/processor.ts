/**
 * Worker 池：把图片预处理任务分发给固定数量的 Worker，避免一次性创建大量 Worker 占满内存。
 */
import type { ExifInfo } from "../types";

export interface ImageJob {
  id: string;
  file: File;
}

export interface ProcessResult {
  id: string;
  thumbnail?: Blob;
  exif?: ExifInfo;
  width?: number;
  height?: number;
  error?: string;
}

export async function processImages(
  jobs: ImageJob[],
  maxSize: number,
  concurrency: number,
  onResult: (result: ProcessResult) => void
): Promise<void> {
  if (jobs.length === 0) return;
  const workerCount = Math.max(1, Math.min(concurrency, jobs.length));
  const queue: ImageJob[] = [...jobs];
  let remaining = jobs.length;

  return new Promise<void>((resolveAll) => {
    const workers: Worker[] = [];

    const finishOne = (result: ProcessResult) => {
      onResult(result);
      remaining -= 1;
      if (remaining === 0) {
        workers.forEach((w) => w.terminate());
        resolveAll();
      }
    };

    for (let i = 0; i < workerCount; i++) {
      const worker = new Worker(new URL("../workers/exif.worker.ts", import.meta.url), { type: "module" });
      workers.push(worker);
      let current: ImageJob | null = null;

      worker.onmessage = (event: MessageEvent<ProcessResult>) => {
        finishOne(event.data);
        const next = queue.shift();
        if (next) {
          current = next;
          worker.postMessage({ id: next.id, file: next.file, maxSize });
        }
      };
      worker.onerror = (event) => {
        const failedId = current?.id ?? "unknown";
        finishOne({ id: failedId, error: event.message || "Worker 执行异常" });
        const next = queue.shift();
        if (next) {
          current = next;
          worker.postMessage({ id: next.id, file: next.file, maxSize });
        }
      };

      const first = queue.shift();
      if (first) {
        current = first;
        worker.postMessage({ id: first.id, file: first.file, maxSize });
      }
    }
  });
}

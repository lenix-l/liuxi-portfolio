import { useRef } from "react";
import type { UploadProgress } from "../types";

interface UploadPanelProps {
  onFiles: (files: FileList) => void;
  progress: Record<string, UploadProgress>;
  batchMessage: string;
  totalCount: number;
  readyCount: number;
}

export default function UploadPanel({ onFiles, progress, batchMessage, totalCount, readyCount }: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const uploading = Object.values(progress).filter((p) => p.status === "uploading");

  return (
    <section className="upload-panel card">
      <div className="upload-head">
        <div>
          <h2>素材上传</h2>
          <p className="muted small">
            已处理 {readyCount} / {totalCount} 张 · 预处理在 Web Worker 中完成，原始素材不出网
          </p>
        </div>
        <div className="upload-actions">
          <input
            ref={inputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            multiple
            hidden
            onChange={(e) => {
              if (e.target.files && e.target.files.length > 0) {
                onFiles(e.target.files);
                e.target.value = "";
              }
            }}
          />
          <button onClick={() => inputRef.current?.click()}>选择照片</button>
        </div>
      </div>
      {batchMessage && <div className="batch-message">{batchMessage}</div>}
      {uploading.length > 0 && (
        <ul className="progress-list">
          {uploading.slice(0, 5).map((p) => (
            <li key={p.photoId}>
              <span className="progress-name">{p.photoId.split("-").slice(-1)[0]}</span>
              <span className="progress-bar">
                <i style={{ width: `${p.percent}%` }} />
              </span>
              <span className="muted small">
                {p.uploadedChunks}/{p.totalChunks} 片
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

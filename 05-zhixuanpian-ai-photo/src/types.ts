export interface ExifInfo {
  make?: string;
  model?: string;
  dateTime?: string;
  orientation: number;
  width: number;
  height: number;
}

export interface PhotoItem {
  id: string;
  fileName: string;
  size: number;
  /** 本地 object URL，原始素材不出网 */
  previewUrl: string;
  thumbnailBlob?: Blob;
  exif?: ExifInfo;
  width?: number;
  height?: number;
  status: "pending" | "processing" | "ready" | "error";
  error?: string;
  tags: string[];
  /** CLIP embedding（由后端返回） */
  embedding?: number[];
  /** 本地规则打分：清晰度 / 曝光 / 构图熵 */
  score?: number;
  /** 连拍分组 ID（embedding 相似度 >= 0.92 归为一组） */
  burstGroup?: string;
  /** 人工标记是否入选 */
  picked?: boolean;
}

export interface FilterCondition {
  timeOfDay?: "morning" | "afternoon" | "evening" | "night";
  orientation?: "landscape" | "portrait" | "square";
  tags?: string[];
  minScore?: number;
  burst?: "keep-best" | "all";
  keyword?: string;
}

export interface UploadProgress {
  photoId: string;
  uploadedChunks: number;
  totalChunks: number;
  percent: number;
  status: "uploading" | "done" | "error" | "fallback";
  message?: string;
}

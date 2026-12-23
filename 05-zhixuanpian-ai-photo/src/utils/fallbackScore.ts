/**
 * 模型不可用时的本地降级打分：清晰度（拉普拉斯方差）+ 曝光 + 构图熵。
 * 输入为缩略图 ImageData，输出 0~100 的分数。
 */
export interface ScoreBreakdown {
  sharpness: number;
  exposure: number;
  composition: number;
  total: number;
}

function toGray(data: Uint8ClampedArray, width: number, height: number): Float32Array {
  const gray = new Float32Array(width * height);
  for (let i = 0, p = 0; i < data.length; i += 4, p++) {
    gray[p] = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
  }
  return gray;
}

/** 拉普拉斯方差：值越大边缘越清晰，对失焦/抖动敏感。 */
export function laplacianVariance(gray: Float32Array, width: number, height: number): number {
  if (width < 3 || height < 3) return 0;
  let sum = 0;
  let sumSq = 0;
  let count = 0;
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      const i = y * width + x;
      const lap =
        4 * gray[i] - gray[i - 1] - gray[i + 1] - gray[i - width] - gray[i + width];
      sum += lap;
      sumSq += lap * lap;
      count++;
    }
  }
  if (count === 0) return 0;
  const mean = sum / count;
  return sumSq / count - mean * mean;
}

/** 构图熵：把画面分成 4x4 网格，统计亮度分布熵，过低（死白/死黑）扣分。 */
export function compositionEntropy(gray: Float32Array, width: number, height: number): number {
  const grid = 4;
  const cellMeans: number[] = [];
  const cw = Math.floor(width / grid);
  const ch = Math.floor(height / grid);
  for (let gy = 0; gy < grid; gy++) {
    for (let gx = 0; gx < grid; gx++) {
      let sum = 0;
      let n = 0;
      for (let y = gy * ch; y < (gy + 1) * ch; y++) {
        for (let x = gx * cw; x < (gx + 1) * cw; x++) {
          sum += gray[y * width + x];
          n++;
        }
      }
      cellMeans.push(n === 0 ? 0 : sum / n / 255);
    }
  }
  const bins = new Array(8).fill(0);
  for (const v of cellMeans) bins[Math.min(7, Math.floor(v * 8))]++;
  let entropy = 0;
  for (const b of bins) {
    if (b > 0) {
      const p = b / cellMeans.length;
      entropy -= p * Math.log2(p);
    }
  }
  return entropy / Math.log2(8);
}

export function scoreImageData(data: Uint8ClampedArray, width: number, height: number): ScoreBreakdown {
  const gray = toGray(data, width, height);
  const lapVar = laplacianVariance(gray, width, height);
  // 经验映射：拉普拉斯方差 0~800 映射到 0~1，超过 800 视为足够清晰
  const sharpness = Math.min(1, lapVar / 800);

  let brightness = 0;
  for (let i = 0; i < gray.length; i++) brightness += gray[i];
  brightness = brightness / Math.max(1, gray.length) / 255;
  // 平均亮度在 0.35~0.65 之间最佳，过暗或过曝线性衰减
  const exposure = Math.max(0, 1 - Math.abs(brightness - 0.5) * 2.5);

  const composition = compositionEntropy(gray, width, height);
  const total = Math.round((sharpness * 0.55 + exposure * 0.25 + composition * 0.2) * 100);
  return { sharpness, exposure, composition, total };
}

/** 从 object URL 读取图片并打分（用于模型不可用时的降级）。 */
export async function scorePhotoUrl(url: string, maxSize = 128): Promise<ScoreBreakdown> {
  const img = new Image();
  img.crossOrigin = "anonymous";
  await new Promise<void>((resolve, reject) => {
    img.onload = () => resolve();
    img.onerror = () => reject(new Error("图片加载失败"));
    img.src = url;
  });
  const scale = Math.min(1, maxSize / Math.max(img.width, img.height));
  const width = Math.max(3, Math.round(img.width * scale));
  const height = Math.max(3, Math.round(img.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("Canvas 不可用");
  ctx.drawImage(img, 0, 0, width, height);
  const imageData = ctx.getImageData(0, 0, width, height);
  return scoreImageData(imageData.data, width, height);
}

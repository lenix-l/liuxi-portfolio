/// <reference lib="webworker" />
/**
 * 图片预处理 Worker：
 * 1. 解析 JPEG 的 EXIF（相机型号、拍摄时间、方向、原始尺寸）
 * 2. 按 EXIF Orientation 做方向校正
 * 3. 用 OffscreenCanvas 生成最长边 maxSize 的缩略图（JPEG 0.82），回传给主线程用于图库渲染与上传
 *
 * 放在 Worker 中执行，避免解析与缩放阻塞主线程导致图库卡顿。
 */
import type { ExifInfo } from "../types";

interface WorkerRequest {
  id: string;
  file: File;
  maxSize: number;
}

interface WorkerResponse {
  id: string;
  exif?: ExifInfo;
  thumbnail?: Blob;
  width?: number;
  height?: number;
  error?: string;
}

/** 读取 JPEG APP1 段中的 TIFF 结构，解析常用 IFD0 / ExifIFD 标签。 */
function parseExif(buffer: ArrayBuffer): ExifInfo {
  const view = new DataView(buffer);
  const info: ExifInfo = { orientation: 1, width: 0, height: 0 };
  if (view.getUint16(0) !== 0xffd8) {
    return info;
  }
  let offset = 2;
  while (offset + 4 < view.byteLength) {
    const marker = view.getUint16(offset);
    if ((marker & 0xff00) !== 0xff00) break;
    const size = view.getUint16(offset + 2);
    if (marker === 0xffe1) {
      const exifStart = offset + 4;
      if (view.getUint32(exifStart) !== 0x45786966) break; // "Exif"
      const tiffStart = exifStart + 6;
      const littleEndian = view.getUint16(tiffStart) === 0x4949;
      const read16 = (p: number) => view.getUint16(p, littleEndian);
      const read32 = (p: number) => view.getUint32(p, littleEndian);
      const readAscii = (p: number, len: number) => {
        let s = "";
        for (let i = 0; i < len - 1; i++) {
          const c = view.getUint8(p + i);
          if (c === 0) break;
          s += String.fromCharCode(c);
        }
        return s;
      };
      const ifd0 = tiffStart + read32(tiffStart + 4);
      const readIfd = (ifdOffset: number, handler: (tag: number, type: number, count: number, valueOffset: number) => void) => {
        const entries = read16(ifdOffset);
        for (let i = 0; i < entries; i++) {
          const entry = ifdOffset + 2 + i * 12;
          const tag = read16(entry);
          const type = read16(entry + 2);
          const count = read32(entry + 4);
          const valueOffset = entry + 8;
          handler(tag, type, count, valueOffset);
        }
      };
      let exifIfdOffset = 0;
      readIfd(ifd0, (tag, type, count, valueOffset) => {
        if (tag === 0x010f) info.make = readAscii(tiffStart + read32(valueOffset), count);
        if (tag === 0x0110) info.model = readAscii(tiffStart + read32(valueOffset), count);
        if (tag === 0x0132) info.dateTime = readAscii(tiffStart + read32(valueOffset), count);
        if (tag === 0x0112 && type === 3) info.orientation = read16(valueOffset);
        if (tag === 0x8769) exifIfdOffset = read32(valueOffset);
      });
      if (exifIfdOffset) {
        readIfd(tiffStart + exifIfdOffset, (tag, type, count, valueOffset) => {
          if (tag === 0x9003) info.dateTime = readAscii(tiffStart + read32(valueOffset), count);
          if (tag === 0xa002 && type === 4) info.width = read32(valueOffset);
          if (tag === 0xa003 && type === 4) info.height = read32(valueOffset);
        });
      }
      break;
    }
    offset += 2 + size;
  }
  return info;
}

self.onmessage = async (event: MessageEvent<WorkerRequest>) => {
  const { id, file, maxSize } = event.data;
  try {
    const buffer = await file.arrayBuffer();
    const exif = parseExif(buffer);
    const bitmap = await createImageBitmap(new Blob([buffer], { type: file.type }), {
      imageOrientation: "from-image",
    });
    const scale = Math.min(1, maxSize / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));

    let thumbnail: Blob;
    if (typeof OffscreenCanvas !== "undefined") {
      const canvas = new OffscreenCanvas(width, height);
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("OffscreenCanvas 2d context unavailable");
      ctx.drawImage(bitmap, 0, 0, width, height);
      thumbnail = await canvas.convertToBlob({ type: "image/jpeg", quality: 0.82 });
    } else {
      // 极老浏览器兜底：直接回传原文件，由主线程 <img> 渲染
      thumbnail = file;
    }
    bitmap.close();
    const response: WorkerResponse = { id, exif, thumbnail, width, height };
    self.postMessage(response);
  } catch (err) {
    const response: WorkerResponse = {
      id,
      error: err instanceof Error ? err.message : "图片预处理失败",
    };
    self.postMessage(response);
  }
};

export {};

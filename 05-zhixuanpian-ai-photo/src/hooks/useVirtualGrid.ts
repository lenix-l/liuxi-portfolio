import { useEffect, useMemo, useRef, useState } from "react";

export interface VirtualGridOptions {
  /** 单元格宽度（正方形） */
  itemWidth: number;
  gap: number;
  overscanRows?: number;
}

export interface VirtualCell {
  index: number;
  top: number;
  left: number;
}

/**
 * 虚拟滚动网格：只渲染可视区域（含少量 overscan）的单元格，
 * 支撑万张级素材图库的流畅滚动。
 */
export function useVirtualGrid(itemCount: number, options: VirtualGridOptions) {
  const { itemWidth, gap, overscanRows = 2 } = options;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [viewport, setViewport] = useState({ width: 0, height: 600, scrollTop: 0 });

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const updateSize = () => {
      setViewport((v) => ({ ...v, width: el.clientWidth, height: el.clientHeight }));
    };
    updateSize();
    const onScroll = () => {
      setViewport((v) => ({ ...v, scrollTop: el.scrollTop }));
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    const observer = new ResizeObserver(updateSize);
    observer.observe(el);
    return () => {
      el.removeEventListener("scroll", onScroll);
      observer.disconnect();
    };
  }, []);

  const { columns, totalHeight, cells } = useMemo(() => {
    const cols = Math.max(1, Math.floor((viewport.width + gap) / (itemWidth + gap)));
    const rowHeight = itemWidth + gap;
    const rows = Math.ceil(itemCount / cols);
    const startRow = Math.max(0, Math.floor(viewport.scrollTop / rowHeight) - overscanRows);
    const endRow = Math.min(rows, Math.ceil((viewport.scrollTop + viewport.height) / rowHeight) + overscanRows);
    const result: VirtualCell[] = [];
    for (let r = startRow; r < endRow; r++) {
      for (let c = 0; c < cols; c++) {
        const index = r * cols + c;
        if (index >= itemCount) break;
        result.push({ index, top: r * rowHeight, left: c * (itemWidth + gap) });
      }
    }
    return { columns: cols, totalHeight: rows * rowHeight, cells: result };
  }, [itemCount, itemWidth, gap, overscanRows, viewport.width, viewport.height, viewport.scrollTop]);

  return { containerRef, columns, totalHeight, cells };
}

import { useVirtualGrid } from "../hooks/useVirtualGrid";
import type { PhotoItem } from "../types";

interface GalleryProps {
  photos: PhotoItem[];
  onTogglePick: (id: string) => void;
}

const CELL_SIZE = 168;
const GAP = 10;

export default function Gallery({ photos, onTogglePick }: GalleryProps) {
  const { containerRef, totalHeight, cells } = useVirtualGrid(photos.length, {
    itemWidth: CELL_SIZE,
    gap: GAP,
    overscanRows: 2,
  });

  return (
    <div className="gallery" ref={containerRef}>
      {photos.length === 0 && <div className="empty">还没有素材，先上传一批照片吧</div>}
      <div className="gallery-canvas" style={{ height: totalHeight }}>
        {cells.map(({ index, top, left }) => {
          const photo = photos[index];
          return (
            <div
              key={photo.id}
              className={`cell ${photo.picked ? "picked" : ""} status-${photo.status}`}
              style={{ top, left, width: CELL_SIZE, height: CELL_SIZE }}
              title={`${photo.fileName}${photo.exif?.dateTime ? ` · ${photo.exif.dateTime}` : ""}`}
            >
              {photo.previewUrl ? (
                <img src={photo.previewUrl} alt={photo.fileName} loading="lazy" decoding="async" />
              ) : (
                <div className="placeholder">{photo.status === "error" ? "解析失败" : "处理中…"}</div>
              )}
              <div className="cell-top">
                {typeof photo.score === "number" && <span className="score">{photo.score}</span>}
                {photo.burstGroup && <span className="burst">{photo.burstGroup.replace("burst-", "连拍")}</span>}
              </div>
              <div className="cell-bottom">
                <span className="tags">{photo.tags.slice(0, 3).join(" · ")}</span>
                <button
                  className="pick-btn"
                  onClick={() => onTogglePick(photo.id)}
                  aria-label={photo.picked ? "取消入选" : "入选"}
                >
                  {photo.picked ? "★" : "☆"}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

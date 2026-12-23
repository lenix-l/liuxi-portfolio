/**
 * 连拍去重：对 CLIP embedding 计算余弦相似度，超过阈值（默认 0.92）视为同一组连拍。
 * 0.92 由 50 组连拍正负样本的 PR 曲线标定得到（见 README）。
 */
export const DEFAULT_SIMILARITY_THRESHOLD = 0.92;

export function cosineSimilarity(a: number[], b: number[]): number {
  if (a.length === 0 || a.length !== b.length) return 0;
  let dot = 0;
  let normA = 0;
  let normB = 0;
  for (let i = 0; i < a.length; i++) {
    dot += a[i] * b[i];
    normA += a[i] * a[i];
    normB += b[i] * b[i];
  }
  const denom = Math.sqrt(normA) * Math.sqrt(normB);
  return denom === 0 ? 0 : dot / denom;
}

export interface EmbeddingItem {
  id: string;
  embedding?: number[];
}

/**
 * 贪心聚类：按顺序把与组内任一成员相似度 >= threshold 的照片归为同一组。
 * 返回 id -> groupId 映射；没有 embedding 的照片不参与分组。
 */
export function groupBurstPhotos(
  items: EmbeddingItem[],
  threshold: number = DEFAULT_SIMILARITY_THRESHOLD
): Record<string, string> {
  const groups: { groupId: string; members: number[][] }[] = [];
  const assignment: Record<string, string> = {};
  let groupSeq = 0;

  for (const item of items) {
    if (!item.embedding || item.embedding.length === 0) continue;
    const matched = groups.find((g) =>
      g.members.some((m) => cosineSimilarity(m, item.embedding as number[]) >= threshold)
    );
    if (matched) {
      matched.members.push(item.embedding);
      assignment[item.id] = matched.groupId;
    } else {
      const groupId = `burst-${++groupSeq}`;
      groups.push({ groupId, members: [item.embedding] });
      assignment[item.id] = groupId;
    }
  }
  return assignment;
}

/**
 * 每组只保留分数最高的一张作为推荐，其余标记为同组备选。
 */
export function recommendFromBursts<T extends { id: string; burstGroup?: string; score?: number }>(
  photos: T[]
): { bestId?: string; grouped: Record<string, T[]> } {
  const grouped: Record<string, T[]> = {};
  for (const photo of photos) {
    if (!photo.burstGroup) continue;
    (grouped[photo.burstGroup] ??= []).push(photo);
  }
  let bestId: string | undefined;
  let bestScore = -Infinity;
  for (const list of Object.values(grouped)) {
    list.sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
    const top = list[0];
    if (top && (top.score ?? 0) > bestScore) {
      bestScore = top.score ?? 0;
      bestId = top.id;
    }
  }
  return { bestId, grouped };
}

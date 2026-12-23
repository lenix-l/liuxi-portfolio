/**
 * 对话式选片：把自然语言指令解析为结构化筛选条件。
 * 优先走后端 Function Calling；后端不可用时用本地规则解析兜底，筛选本身在前端本地执行，原始素材不出网。
 */
import type { FilterCondition, PhotoItem } from "../types";

const TIME_RULES: { key: NonNullable<FilterCondition["timeOfDay"]>; words: string[] }[] = [
  { key: "morning", words: ["上午", "早上", "清晨", "日出"] },
  { key: "afternoon", words: ["下午", "午后"] },
  { key: "evening", words: ["傍晚", "黄昏", "日落", "夕阳"] },
  { key: "night", words: ["晚上", "夜晚", "夜景", "星空"] },
];

const TAG_WORDS: Record<string, string[]> = {
  人像: ["人像", "人物", "模特", "合影", "小姐姐", "人"],
  风景: ["风景", "风光", "山", "海", "湖", "天空"],
  建筑: ["建筑", "楼房", "桥梁", "校园"],
  夜景: ["夜景", "夜晚", "灯光"],
  活动: ["活动", "比赛", "会议", "演出"],
};

export function parseFilterLocally(text: string): FilterCondition {
  const condition: FilterCondition = {};
  const normalized = text.trim();

  for (const rule of TIME_RULES) {
    if (rule.words.some((w) => normalized.includes(w))) {
      condition.timeOfDay = rule.key;
      break;
    }
  }

  if (/横构图|横屏|横向|横图/.test(normalized)) condition.orientation = "landscape";
  else if (/竖构图|竖屏|竖向|竖图/.test(normalized)) condition.orientation = "portrait";
  else if (/方构图|正方形|方形/.test(normalized)) condition.orientation = "square";

  const tags: string[] = [];
  for (const [tag, words] of Object.entries(TAG_WORDS)) {
    if (words.some((w) => normalized.includes(w))) tags.push(tag);
  }
  if (tags.length > 0) condition.tags = tags;

  const minScoreMatch = normalized.match(/(\d{2,3})\s*分以上/);
  if (minScoreMatch) condition.minScore = Math.min(100, Number(minScoreMatch[1]));

  if (/连拍|重复|相似|去重/.test(normalized)) condition.burst = "keep-best";
  if (/全部|所有/.test(normalized)) condition.burst = "all";

  const keywordMatch = normalized.match(/包含[“"']?(.+?)[”"']?的/);
  if (keywordMatch) condition.keyword = keywordMatch[1];
  return condition;
}

export function parseTimeOfDay(dateTime?: string): FilterCondition["timeOfDay"] | undefined {
  if (!dateTime) return undefined;
  const m = dateTime.match(/(\d{2}):(\d{2})/);
  if (!m) return undefined;
  const hour = Number(m[1]);
  if (hour >= 5 && hour < 11) return "morning";
  if (hour >= 11 && hour < 17) return "afternoon";
  if (hour >= 17 && hour < 20) return "evening";
  return "night";
}

export function applyFilter(photos: PhotoItem[], condition: FilterCondition): PhotoItem[] {
  return photos.filter((photo) => {
    if (condition.orientation) {
      const w = photo.width ?? 0;
      const h = photo.height ?? 0;
      if (w > 0 && h > 0) {
        const actual = Math.abs(w - h) / Math.max(w, h) < 0.05 ? "square" : w > h ? "landscape" : "portrait";
        if (actual !== condition.orientation) return false;
      }
    }
    if (condition.timeOfDay) {
      const actual = parseTimeOfDay(photo.exif?.dateTime);
      if (actual && actual !== condition.timeOfDay) return false;
    }
    if (condition.tags && condition.tags.length > 0) {
      const hasTag = condition.tags.some((t) => photo.tags.includes(t));
      if (!hasTag) return false;
    }
    if (typeof condition.minScore === "number" && (photo.score ?? 0) < condition.minScore) {
      return false;
    }
    if (condition.keyword) {
      const kw = condition.keyword.toLowerCase();
      if (!photo.fileName.toLowerCase().includes(kw)) return false;
    }
    if (condition.burst === "keep-best") {
      // 同一连拍组只保留分数最高的一张
      const sameGroup = photos.filter((p) => p.burstGroup && p.burstGroup === photo.burstGroup);
      if (sameGroup.length > 1) {
        const best = sameGroup.reduce((a, b) => ((b.score ?? 0) > (a.score ?? 0) ? b : a));
        if (best.id !== photo.id) return false;
      }
    }
    return true;
  });
}

export interface FunctionCallResult {
  condition: FilterCondition;
  source: "llm" | "local";
}

/**
 * 调用后端 Function Calling 接口解析指令；超时或失败时降级为本地规则解析。
 */
export async function parseFilterWithFallback(text: string, timeoutMs = 2500): Promise<FunctionCallResult> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch("/api/ai/parse-filter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction: text }),
      signal: controller.signal,
    });
    if (!resp.ok) throw new Error(`解析接口返回 ${resp.status}`);
    const data = (await resp.json()) as { condition?: FilterCondition };
    if (!data.condition) throw new Error("模型未返回筛选条件");
    return { condition: data.condition, source: "llm" };
  } catch {
    return { condition: parseFilterLocally(text), source: "local" };
  } finally {
    clearTimeout(timer);
  }
}

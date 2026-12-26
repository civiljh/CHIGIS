import type { LevelClass, Meta, Metric, MetricKey } from "@/lib/api";
import { messages } from "@/lib/messages";

/** 매우 낮음 → 매우 높음 */
export type Palette = readonly [string, string, string, string, string];

/** 색각 이상에서도 단계가 구별되는지 확인한 값이므로 바꾸지 않는다. */
export const PALETTES: Readonly<Record<MetricKey, Palette>> = {
  risk: ["#f9c79d", "#f29a67", "#e16639", "#b93c27", "#82241e"],
  confidence: ["#afdbe9", "#77bfd7", "#419dbf", "#1c779d", "#0d5073"],
  uncertainty: ["#eec3e4", "#da9ad0", "#bf6fba", "#98499b", "#6a2c72"],
};

/**
 * 불확실성에 겹치는 점무늬. 적록 색각 이상에서는 신뢰도의 파랑과 불확실성의 보라가 거의 같아 보여
 * 무늬로도 구별한다. 지도와 범례가 같은 값을 쓴다. 등급 1–3은 `dark`, 4–5는 `light`.
 */
export const UNCERTAINTY_DOTS: {
  readonly dark: string;
  readonly light: string;
  readonly spacingPx: number;
  readonly diameterPx: number;
} = {
  dark: "rgba(27, 38, 43, 0.6)",
  light: "rgba(255, 255, 255, 0.75)",
  spacingPx: 6,
  diameterPx: 2,
};

/** 점수가 들어가는 등급. 경계값은 위 등급에 속한다. */
export function classOf(score: number, classes: readonly LevelClass[]): LevelClass {
  let found: LevelClass | undefined;
  let highest = Number.NEGATIVE_INFINITY;
  for (const item of classes) {
    highest = Math.max(highest, item.max);
    if (score >= item.min && (found === undefined || item.min > found.min)) found = item;
  }
  // NaN은 모든 비교가 거짓이라 여기에 걸린다.
  if (found === undefined || !(score <= highest)) {
    throw new RangeError("점수가 등급 범위를 벗어났습니다.");
  }
  return found;
}

/** 범례의 구간 문구: "35 미만", "35–65", "95 이상" */
export function rangeLabel(item: LevelClass, classes: readonly LevelClass[]): string {
  const lowest = Math.min(...classes.map((other) => other.min));
  const highest = Math.max(...classes.map((other) => other.min));
  if (item.min === lowest) return messages.format.below(item.max);
  if (item.min === highest) return messages.format.atLeast(item.min);
  return `${item.min}–${item.max}`;
}

export function metricOf(meta: Meta, key: MetricKey): Metric {
  const metric = meta.metrics.find((item) => item.key === key);
  if (metric === undefined) throw new Error(`분석 정보에 ${key} 지표가 없습니다.`);
  return metric;
}

/**
 * 모델 비교(`meta.model_comparison`)를 안내 화면의 표와 문장으로 바꾸는 순수 함수.
 * 비교한 모델은 위험도에 쓰지 않는다.
 */
import type { Captured, ComparisonModelKey, ModelComparison, ModelDifference } from "@/lib/api";
import { formatPercent } from "@/lib/format";
import { evidenceMessages } from "./messages.ko";

/** 화면에는 이 완충의 전체 지수를 이 두 면적 비율에서 보인다. */
export const COMPARISON_BUFFER_M = 1000;
export const COMPARISON_AREA_PERCENTS = [15, 65] as const;

export interface ComparisonRow {
  key: ComparisonModelKey;
  name: string;
  captured: Captured | null;
  /** 다른 줄이 견주는 기준(지금 방식)인가 */
  baseline: boolean;
  /** 기준 줄이거나 값이 없으면 `null` */
  difference: ModelDifference | null;
}

export interface ComparisonTable {
  areaPercent: number;
  rows: ComparisonRow[];
}

export interface AdoptionRow {
  key: ComparisonModelKey;
  name: string;
  met: boolean;
}

const atArea = <T extends { area_percent: number }>(list: readonly T[], areaPercent: number): T | null =>
  list.find((item) => item.area_percent === areaPercent) ?? null;

/** 1km 완충의 결과가 없으면 `null` */
export function comparisonTables(comparison: ModelComparison): ComparisonTable[] | null {
  const entry = comparison.by_buffer.find((item) => item.buffer_m === COMPARISON_BUFFER_M);
  if (entry === undefined) return null;
  return COMPARISON_AREA_PERCENTS.map((areaPercent) => ({
    areaPercent,
    rows: comparison.models.map(({ key, name }) => ({
      key,
      name,
      captured: atArea(entry.full[key], areaPercent),
      baseline: key === "current",
      difference: key === "current" ? null : atArea(entry.differences.full[key], areaPercent),
    })),
  }));
}

/** 범위가 0을 포함하는가. 끝이 정확히 0이면 포함한 것이다. */
export function includesZero({ low, high }: ModelDifference): boolean {
  return low <= 0 && high >= 0;
}

/** 부호를 붙인 소수 첫째 자리 수. 반올림해서 0이면 부호를 붙이지 않는다. */
function signed(value: number): string {
  const magnitude = formatPercent(Math.abs(value)).slice(0, -1);
  if (magnitude === "0.0") return magnitude;
  return `${value > 0 ? "+" : "−"}${magnitude}`;
}

export function differenceText(value: number): string {
  return `${signed(value)}%p`;
}

/** 음수가 섞이므로 `–`가 아니라 `~`로 잇는다. */
export function differenceRangeText({ low, high }: ModelDifference): string {
  return `${signed(low)}~${signed(high)}%p`;
}

/** 받침이 없거나 ㄹ 받침이면 "로", 다른 받침이면 "으로". 한글이 아닌 끝에는 "로"를 붙인다. */
export function withDirectionParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1);
  if (code < 0xac00 || code > 0xd7a3) return `${word}로`;
  const final = (code - 0xac00) % 28;
  return `${word}${final === 0 || final === 8 ? "로" : "으로"}`;
}

/** 무엇으로 바꿔 보았는지와, 위험도에는 쓰지 않았다는 두 문장 */
export function introSentences(comparison: ModelComparison): string[] {
  const messages = evidenceMessages.comparison;
  const names = comparison.models.filter((model) => model.key !== "current").map((model) => model.name);
  return [messages.replaced(withDirectionParticle(names.join(", "))), messages.notUsed];
}

export function adoptionRows(comparison: ModelComparison): AdoptionRow[] {
  return comparison.models.flatMap(({ key, name }) => {
    const result = comparison.adoption.models.find((item) => item.key === key);
    return result ? [{ key, name, met: result.met }] : [];
  });
}

/** 검증 결과(`meta.validation`)를 안내 화면의 표와 문장으로 바꾸는 순수 함수. */
import type { Captured, Validation } from "@/lib/api";
import { formatCount, formatPercent } from "@/lib/format";
import { bufferText } from "./format";
import { evidenceMessages } from "./messages.ko";

/** 알려진 유산이 가까이 없는 경우를 비교할 때 쓰는 면적 비율 */
export const DISTANCE_AREA_PERCENT = 15;

export interface ValidationRow {
  areaPercent: number;
  full: Captured | null;
  proximityOnly: Captured | null;
  random: Captured | null;
}

export interface DistanceRow {
  bufferM: number;
  full: Captured | null;
  environmentOnly: Captured | null;
  /** 전체 지수가 무작위(면적 비율)보다 낮은가 */
  belowRandom: boolean;
}

const atArea = (list: readonly Captured[] | undefined, areaPercent: number): Captured | null =>
  list?.find((item) => item.area_percent === areaPercent) ?? null;

const comparisonOf = (validation: Validation, key: string) =>
  validation.comparisons.find((item) => item.key === key);

export function comparisonName(validation: Validation, key: string, fallback: string): string {
  return comparisonOf(validation, key)?.name ?? fallback;
}

export function validationRows(validation: Validation): ValidationRow[] {
  const proximity = comparisonOf(validation, "proximity_only")?.captured;
  const random = comparisonOf(validation, "random")?.captured;
  return validation.captured.map((full) => ({
    areaPercent: full.area_percent,
    full,
    proximityOnly: atArea(proximity, full.area_percent),
    random: atArea(random, full.area_percent),
  }));
}

/** 거리를 뺀 결과 가운데 뺀 거리가 있는 것만, 가까운 것부터 */
export function distanceRows(validation: Validation): DistanceRow[] {
  return validation.by_distance
    .filter((entry) => entry.buffer_m > 0)
    .sort((a, b) => a.buffer_m - b.buffer_m)
    .map((entry) => {
      const full = atArea(entry.full, DISTANCE_AREA_PERCENT);
      const site = full?.site_percent ?? null;
      return {
        bufferM: entry.buffer_m,
        full,
        environmentOnly: atArea(entry.environment_only, DISTANCE_AREA_PERCENT),
        belowRandom: site !== null && site < DISTANCE_AREA_PERCENT,
      };
    });
}

/** 90% 범위. 끝이 하나라도 없으면 `null` */
export function intervalText({ low, high }: Captured): string | null {
  if (low === null || high === null) return null;
  return `${formatPercent(low).slice(0, -1)}–${formatPercent(high)}`;
}

/** 검증 방법을 두 문장으로. 방법 문장은 서버가 준 것을 그대로 쓴다. */
export function methodSentences(validation: Validation): string[] {
  const messages = evidenceMessages.validation;
  return [
    messages.method(validation.method, formatCount(validation.site_count), formatCount(validation.block_count)),
    validation.buffer_m > 0 ? messages.procedure(bufferText(validation.buffer_m)) : messages.procedureNoBuffer,
  ];
}

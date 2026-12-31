/**
 * 비교표의 값 표기. 버림과 반올림은 `lib/format`과 같지만, 열끼리 견주므로 단위를 바꾸지 않는다
 * (면적은 늘 ㎡, 거리는 늘 m). `units`는 화면에 적은 값 그대로의 정수라, 차이를 이것끼리 빼면
 * 사용자가 빼 본 값과 같다. 뺄 수 없는 말("1㎡ 미만" 등)이면 `null`이다.
 */
import { formatCount, formatPercent, formatScore } from "@/lib/format";
import { messages } from "@/lib/messages";
import { analyzedShare } from "@/lib/zone/analyzed-share";
import { zoneMessages } from "@/lib/zone/messages";
import { alternativeMessages } from "./messages";
import type { Digest } from "./model";

export interface Shown {
  text: string;
  units: number | null;
}

export type Unit = "area" | "distance" | "volume" | "percent" | "score" | "count";

/** `lib/format`처럼 부동소수점 오차를 먼저 없앤다. */
const clean = (value: number) => Math.round(value * 1e6) / 1e6 + 0;

/** 넓이(㎡, 버림) */
export function area(value: number): Shown {
  const cleaned = clean(value);
  if (cleaned > 0 && cleaned < 1) return { text: messages.format.underOneSquareMeter, units: null };
  const meters = Math.floor(cleaned) + 0;
  return { text: messages.format.squareMeters(formatCount(meters)), units: meters };
}

/** 거리(m, 반올림) */
export function distance(value: number): Shown {
  const meters = Math.round(clean(value)) + 0;
  return { text: messages.format.meters(formatCount(meters)), units: meters };
}

/** 부피(㎥, 버림) */
export function volume(value: number): Shown {
  const cubic = Math.floor(clean(value)) + 0;
  return { text: zoneMessages.result.volumeValue(formatCount(cubic)), units: cubic };
}

/** 점수(소수 첫째 자리, 버림) */
export function score(value: number): Shown {
  return { text: formatScore(value), units: Math.floor(clean(value * 10)) };
}

/** 비율(소수 첫째 자리) */
export function percent(value: number): Shown {
  return { text: formatPercent(value), units: Math.round(clean(value) * 10) + 0 };
}

/** 분석한 비율. 구역 화면과 같은 글을 쓰고, 그 글의 수를 0.1% 단위의 정수로 함께 준다. */
export function analyzed(digest: Digest): Shown {
  const zone = {
    area_m2: digest.area,
    analyzed_area_m2: digest.analyzedArea,
    excluded_area_m2: digest.excludedArea,
    outside_area_m2: digest.outsideArea,
  };
  const { percent: written } = analyzedShare(zone);
  if (zone.excluded_area_m2 === 0 && zone.outside_area_m2 === 0) return { text: written, units: 1000 };
  // `analyzedShare`와 같은 셈이다.
  const part = Math.max(0, Math.round(zone.analyzed_area_m2 * 10));
  const total = Math.max(1, Math.round(zone.area_m2 * 10));
  const perMille = Math.min(999, Math.floor((part * 1000) / total));
  return { text: written, units: perMille === 0 && part > 0 ? null : perMille };
}

/** 기준안과의 차이를 적는다. 둘 중 하나라도 뺄 수 없으면 `null` */
export function difference(value: Shown, base: Shown, unit: Unit): string | null {
  if (value.units === null || base.units === null) return null;
  const delta = value.units - base.units;
  if (delta === 0) return alternativeMessages.table.same;
  const sign = delta > 0 ? "+" : "−";
  const size = Math.abs(delta);
  const tenths = (size / 10).toFixed(1);
  const words = alternativeMessages.values;
  switch (unit) {
    case "area":
      return `${sign}${messages.format.squareMeters(formatCount(size))}`;
    case "distance":
      return `${sign}${messages.format.meters(formatCount(size))}`;
    case "volume":
      return `${sign}${zoneMessages.result.volumeValue(formatCount(size))}`;
    case "percent":
      return `${sign}${words.percentPoints(tenths)}`;
    case "score":
      return `${sign}${words.points(tenths)}`;
    case "count":
      return `${sign}${words.counts(formatCount(size))}`;
  }
}

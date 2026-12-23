/**
 * 서버의 값을 화면 표기로 바꾸는 규칙. 화면이 틀리게 적는 것을 잡으려고, 화면 코드(src/lib)를 가져다 쓰지
 * 않고 docs/API.md와 화면 표기 규칙에 따라 여기에 따로 적는다.
 */
import type { CheckStatus, DataStatus, ZoneKind } from "../src/lib/api";

export const STATUS_TEXT: Readonly<Record<DataStatus, string>> = {
  real: "실제 자료 산출",
  experimental: "실험적 산출",
  simulated: "시뮬레이션 데이터",
  unknown: "자료 상태 미확인",
};

export const ZONE_TEXT: Readonly<Record<ZoneKind, string>> = { designated: "지정구역", protection: "보호구역" };

/** 점수는 서버가 소수 첫째 자리까지 버려 준다. 화면은 그대로 한 자리를 적는다("100.0"). */
export const scoreText = (score: number): string => score.toFixed(1);

export const percentText = (percent: number): string => `${percent.toFixed(1)}%`;

/** 비율의 90% 범위: "27.7–61.8%" */
export const intervalText = (low: number, high: number): string => `${low.toFixed(1)}–${high.toFixed(1)}%`;

const wholeNumber = (value: number): string => Math.round(value).toLocaleString("en-US");

/** 거리: 1km 미만은 m 정수, 그 이상은 km 소수 첫째 자리 */
export function distanceText(meters: number): string {
  if (Math.round(meters) >= 1000) return `${(Math.round(meters / 100) / 10).toFixed(1)}km`;
  return `${wholeNumber(meters)}m`;
}

/** 지형 값: m는 정수, 각도는 소수 첫째 자리 */
export function measureText(value: number | null, unit: string): string {
  if (value === null) return "자료 없음";
  return unit === "m" ? `${wholeNumber(value)}m` : `${value.toFixed(1)}${unit}`;
}

const boundNumber = (value: number): string => value.toLocaleString("en-US", { maximumFractionDigits: 2 });

/** 요인의 값. m를 반올림해 구간의 위 끝과 같아 보이면("50m 미만"에 "50m") 소수까지 적는다. */
export function factorValueText(value: number, unit: string, rangeMax: number | null): string {
  if (unit === "m" && rangeMax !== null && value < rangeMax && Math.round(value) >= rangeMax) {
    return `${value.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 2 })}${unit}`;
  }
  return measureText(value, unit);
}

/** 요인의 구간: "50m 미만", "5m 이상 15m 미만", "700m 이상" */
export function rangeText(min: number | null, max: number | null, unit: string): string | null {
  if (min === null) return max === null ? null : `${boundNumber(max)}${unit} 미만`;
  if (max === null) return `${boundNumber(min)}${unit} 이상`;
  return `${boundNumber(min)}${unit} 이상 ${boundNumber(max)}${unit} 미만`;
}

/** 좌표는 소수 다섯째 자리까지(약 1m) */
export const coordinateText = (degrees: number): string => degrees.toFixed(5);

/** 문서 제목의 날짜(한국 시간): "2026-12-22" */
export function dateStampText(iso: string): string {
  return new Date(Date.parse(iso) + 9 * 60 * 60 * 1000).toISOString().slice(0, 10);
}

/** 날짜는 언제나 한국 시간: "2026. 12. 22." */
export function dateText(iso: string): string {
  const korea = new Date(Date.parse(iso) + 9 * 60 * 60 * 1000);
  return `${korea.getUTCFullYear()}. ${korea.getUTCMonth() + 1}. ${korea.getUTCDate()}.`;
}

export const CHECK_STATUS_TEXT: Readonly<Record<CheckStatus, string>> = {
  may_apply: "해당할 수 있음",
  not_indicated: "지금 자료로는 해당하지 않음",
  unknown: "확인 필요",
};

/** 부동소수점 오차를 없앤다. 서버가 주는 값은 소수 첫째 자리까지다. */
const clean = (value: number): number => Math.round(value * 1e6) / 1e6;

/**
 * 면적: 서버가 문장에 쓰는 면적과 맞춰 버린다. 1㎢부터는 ㎢ 소수 둘째 자리, 0과 1㎡ 사이는 "1㎡ 미만".
 */
export function areaText(squareMeters: number): string {
  const value = clean(squareMeters);
  if (value > 0 && value < 1) return "1㎡ 미만";
  const meters = Math.floor(value);
  if (meters >= 1_000_000) return `${(Math.floor(meters / 10_000) / 100).toFixed(2)}㎢`;
  return `${meters.toLocaleString("en-US")}㎡`;
}

/** 겹쳐 굴착될 수 있는 범위: "0㎡–27,000㎡". 처음과 끝이 같으면 하나만 */
export const areaRangeText = (min: number, max: number): string =>
  min === max ? areaText(max) : `${areaText(min)}–${areaText(max)}`;

/** 굴착 부피: 버린 정수 */
export const volumeText = (cubicMeters: number): string => `${Math.floor(clean(cubicMeters)).toLocaleString("en-US")}㎥`;

/** 시각은 언제나 한국 시간: "2026. 12. 22. 13:27" */
export function dateTimeText(iso: string): string {
  const korea = new Date(Date.parse(iso) + 9 * 60 * 60 * 1000);
  const two = (value: number) => String(value).padStart(2, "0");
  return `${dateText(iso)} ${two(korea.getUTCHours())}:${two(korea.getUTCMinutes())}`;
}

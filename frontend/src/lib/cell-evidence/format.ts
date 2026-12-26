/** 근거 화면의 구간 끝, 요인 값, 거리 표기. 공통 표기(`@/lib/format`)로는 어긋나 보이는 곳만 따로 적는다. */
import { formatDistance, formatMeasure, withUnit } from "@/lib/format";

const upToTwoDecimals = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });
const atLeastOneDecimal = new Intl.NumberFormat("ko-KR", { minimumFractionDigits: 1, maximumFractionDigits: 2 });

/** 구간 끝값: "50m", "1,100m", "3°" */
export function boundText(bound: number, unit: string): string {
  return withUnit(upToTwoDecimals.format(bound), unit);
}

/**
 * 요인의 값. 지형 값처럼 m를 정수로 적으면 49.6m가 "50m"이 되어 "50m 미만" 구간과 어긋나 보이므로,
 * 그때만 소수까지 적는다.
 */
export function factorValueText(value: number, unit: string, rangeMax: number | null): string {
  if (unit === "m" && rangeMax !== null && value < rangeMax && Math.round(value) >= rangeMax) {
    return withUnit(atLeastOneDecimal.format(value), unit);
  }
  return formatMeasure(value, unit);
}

/**
 * 서버는 구간을 반올림하기 전의 값으로 정하고 값은 소수 첫째 자리로 반올림해 주므로,
 * 값이 구간의 위 끝과 같아 보일 수 있다(예: 경사 6.0°인데 "6° 미만").
 */
export function looksOutsideRange(value: number, rangeMax: number | null): boolean {
  return rangeMax !== null && value >= rangeMax && value - rangeMax < 0.05;
}

/** 완충 거리: "1km", "500m" */
export function bufferText(meters: number): string {
  return meters >= 1000 ? withUnit(upToTwoDecimals.format(meters / 1000), "km") : formatDistance(meters);
}

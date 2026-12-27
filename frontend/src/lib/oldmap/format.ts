/** 화면의 비율 표기. 서버의 값을 다시 반올림하지 않되, 시 전체의 비율만 정수로 적는다. */
import type { Share } from "@/lib/api/oldmap";
import { formatCount, formatPercent } from "@/lib/format";

export const count = (value: number): string => formatCount(value);

/** 0–100의 소수 한 자리. 단위 없이 */
const oneDecimal = (value: number): string => value.toFixed(1);

/** `{ value: "87.9%", range: "83.5–91.3" }` */
export const exactShare = ([value, low, high]: Share): { value: string; range: string } => ({
  value: formatPercent(value),
  range: `${oneDecimal(low)}–${oneDecimal(high)}`,
});

/**
 * 시 전체의 비율을 정수로. 값은 소수 한 자리로 이미 반올림돼 있어 다시 반올림하면 42.45%가 43%가 되므로,
 * 값은 칸 수에서 구하고 범위의 끝만 서버의 값을 반올림한다.
 */
export function wholeShare(cells: number, total: number, [, low, high]: Share): { value: string; range: string } {
  if (total <= 0) throw new RangeError("칸의 수가 있어야 비율을 낼 수 있습니다.");
  return { value: `${Math.round((cells * 100) / total)}%`, range: `${Math.round(low)}–${Math.round(high)}` };
}

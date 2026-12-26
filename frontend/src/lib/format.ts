/** 화면에 쓰는 수치 표기. 숫자가 유한하지 않으면 예외를 낸다. 값이 없음(`null`)과 0을 섞지 않는다. */
import { messages } from "@/lib/messages";

const SQUARE_METERS_PER_SQUARE_KM = 1_000_000;

const whole = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 0 });
const oneDecimal = new Intl.NumberFormat("ko-KR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const twoDecimals = new Intl.NumberFormat("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const koreaTime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  // `hour12: false`는 자정을 "24:00"으로 적는 환경이 있다.
  hourCycle: "h23",
});

/**
 * 부동소수점 오차를 없앤다(84.99999999999999 → 85). 서버가 주는 값은 소수 첫째 자리까지라,
 * 이 자리보다 작은 차이는 버림이나 단위 선택에 영향을 주지 않는다.
 */
function finite(value: number): number {
  if (!Number.isFinite(value)) throw new RangeError("표시할 값은 유한한 숫자여야 합니다.");
  return Math.round(value * 1e6) / 1e6;
}

/** `Math.round`는 -0을 만들 수 있고 그대로 적으면 "-0"이 된다. */
function positiveZero(value: number): number {
  return value + 0;
}

/** 서버가 이미 버림한 값이라 다시 반올림하지 않는다. */
export function formatScore(score: number): string {
  // 0.1 단위로 바꾼 뒤 버린다. 57.99999999999999 × 10처럼 계산에서 생긴 오차는 먼저 정리한다.
  return (Math.floor(finite(score * 10)) / 10).toFixed(1);
}

/** 서버가 만든 문장의 면적(버림)과 어긋나지 않게 버린다. */
export function formatArea(areaM2: number): string {
  const area = finite(areaM2);
  if (area > 0 && area < 1) return messages.format.underOneSquareMeter;
  const meters = positiveZero(Math.floor(area));
  if (meters >= SQUARE_METERS_PER_SQUARE_KM) {
    // ㎢의 소수 둘째 자리 = 1만㎡
    return messages.format.squareKilometers(twoDecimals.format(Math.floor(meters / 10_000) / 100));
  }
  return messages.format.squareMeters(whole.format(meters));
}

export function formatDistance(distanceM: number): string {
  const distance = finite(distanceM);
  const meters = positiveZero(Math.round(distance));
  // 반올림한 뒤에 단위를 정해야 999.6m가 "1,000m"가 아니라 "1.0km"가 된다.
  if (meters >= 1000) return messages.format.kilometers(oneDecimal.format(Math.round(distance / 100) / 10));
  return messages.format.meters(whole.format(meters));
}

export function formatPercent(percent: number): string {
  return `${oneDecimal.format(positiveZero(Math.round(finite(percent) * 10) / 10))}%`;
}

export function formatCount(count: number): string {
  return whole.format(positiveZero(Math.round(finite(count))));
}

/** 단위를 붙인다. 거리 단위는 언어의 모양으로(영어는 띄어 쓴다), 그 밖(`°`)은 붙여 쓴다. */
export function withUnit(written: string, unit: string): string {
  if (unit === "m") return messages.format.meters(written);
  if (unit === "km") return messages.format.kilometers(written);
  return `${written}${unit}`;
}

/** 지형 값: `m`은 정수, 그 밖(`°`)은 소수 첫째 자리 */
export function formatMeasure(value: number | null, unit: string): string {
  if (value === null) return messages.format.noData;
  const number = finite(value);
  if (unit === "m") return messages.format.meters(whole.format(positiveZero(Math.round(number))));
  return withUnit(oneDecimal.format(positiveZero(Math.round(number * 10) / 10)), unit);
}

function koreaParts(iso: string): Record<string, string> {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) throw new RangeError("날짜 형식이 올바르지 않습니다.");
  return Object.fromEntries(koreaTime.formatToParts(date).map((part) => [part.type, part.value]));
}

function dateText(parts: Record<string, string>): string {
  return messages.format.date(parts["year"]!, parts["month"]!, parts["day"]!);
}

/** "2026. 12. 22. 13:27" (항상 한국 시간) */
export function formatDateTime(iso: string): string {
  const parts = koreaParts(iso);
  return messages.format.dateTime(dateText(parts), parts["hour"]!, parts["minute"]!);
}

/** "2026. 12. 22." (항상 한국 시간) */
export function formatDate(iso: string): string {
  return dateText(koreaParts(iso));
}

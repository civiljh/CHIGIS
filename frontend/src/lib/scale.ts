/** 웹 메르카토르 지구 둘레(m). */
const EARTH_CIRCUMFERENCE_M = 40075016.686;
/** MapLibre 벡터 타일 한 장의 화소 수. 줌 z에서 세계 폭은 512 × 2^z 화소다. */
const TILE_SIZE_PX = 512;
/** 화면 화소 하나의 실제 크기(m). OGC 표준 화소 크기 0.28mm. */
const SCREEN_PIXEL_M = 0.00028;

function assertFinite(value: number, name: string): void {
  if (!Number.isFinite(value)) {
    throw new RangeError(`${name}은(는) 유한한 숫자여야 합니다: ${value}`);
  }
}

/** 해당 위도·줌에서 화소 하나가 나타내는 지상 거리(m). */
export function metersPerPixel(latitude: number, zoom: number): number {
  assertFinite(latitude, "위도");
  assertFinite(zoom, "줌");
  const latitudeRadians = (latitude * Math.PI) / 180;
  return (Math.cos(latitudeRadians) * EARTH_CIRCUMFERENCE_M) / (TILE_SIZE_PX * 2 ** zoom);
}

/** 축척 분모 N (1:N). 반올림하지 않은 값이다. */
export function scaleDenominator(latitude: number, zoom: number): number {
  return metersPerPixel(latitude, zoom) / SCREEN_PIXEL_M;
}

export function roundToSignificant(value: number, digits: number): number {
  if (!Number.isInteger(digits) || digits < 1) {
    throw new RangeError(`유효숫자 자릿수는 1 이상의 정수여야 합니다: ${digits}`);
  }
  assertFinite(value, "값");
  if (value === 0) return 0;
  return Number(value.toPrecision(digits));
}

// 사용자 로캘에 따라 구분 기호가 달라지지 않도록 로캘을 고정한다.
const thousandsFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

/** 상태바에 표시할 축척 문자열. 유효숫자 3자리, 천 단위 쉼표. 예: `1:221,000` */
export function formatScale(latitude: number, zoom: number): string {
  const denominator = roundToSignificant(scaleDenominator(latitude, zoom), 3);
  return `1:${thousandsFormat.format(denominator)}`;
}

export interface LngLat {
  lng: number;
  lat: number;
}

export interface FormattedLngLat {
  lng: string;
  lat: string;
}

const DECIMALS = 5;

export function formatCoordinate(value: number): string {
  if (!Number.isFinite(value)) {
    throw new RangeError(`좌표는 유한한 숫자여야 합니다: ${value}`);
  }
  const text = value.toFixed(DECIMALS);
  // 반올림으로 0이 된 음수가 "-0.00000"으로 보이지 않게 한다.
  return Number(text) === 0 ? (0).toFixed(DECIMALS) : text;
}

/** 경도를 -180 이상 180 미만으로 감는다. */
export function wrapLongitude(longitude: number): number {
  return ((((longitude + 180) % 360) + 360) % 360) - 180;
}

export function formatLngLat(point: LngLat): FormattedLngLat {
  return {
    lng: formatCoordinate(wrapLongitude(point.lng)),
    lat: formatCoordinate(point.lat),
  };
}

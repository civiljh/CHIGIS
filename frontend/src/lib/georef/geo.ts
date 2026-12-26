/**
 * 경위도와 m를 바꾸는 작은 함수. 경주의 위도에서는 1°를 경도 111,320m × cos(위도), 위도 110,950m로
 * 보아도 0.12% 안쪽이라 그림(화살표, 거리 비교)에는 충분하다.
 */
import type { LonLatPair, OffsetPair } from "@/lib/api/georef";

export const METERS_PER_DEGREE_LON_EQUATOR = 111_320;
export const METERS_PER_DEGREE_LAT = 110_950;
/** QGIS의 EPSG:3857(웹 메르카토르)이 쓰는 반지름 */
export const MERCATOR_RADIUS_M = 6_378_137;

const radians = (degrees: number): number => (degrees * Math.PI) / 180;

const metersPerDegreeLon = (lat: number): number => METERS_PER_DEGREE_LON_EQUATOR * Math.cos(radians(lat));

/** `from`에서 `to`까지의 [동, 북] (m). 경도의 길이는 `from`의 위도로 잰다. */
export function offsetBetween(from: LonLatPair, to: LonLatPair): OffsetPair {
  return [(to[0] - from[0]) * metersPerDegreeLon(from[1]), (to[1] - from[1]) * METERS_PER_DEGREE_LAT];
}

/** `point`에서 [동, 북] (m)만큼 옮긴 자리 */
export function moveBy(point: LonLatPair, [east, north]: OffsetPair): LonLatPair {
  return [point[0] + east / metersPerDegreeLon(point[1]), point[1] + north / METERS_PER_DEGREE_LAT];
}

export const lengthOf = ([east, north]: OffsetPair): number => Math.hypot(east, north);

export const distanceBetween = (from: LonLatPair, to: LonLatPair): number => lengthOf(offsetBetween(from, to));

/** EPSG:3857의 [x, y] (m) */
export function webMercator([lon, lat]: LonLatPair): readonly [x: number, y: number] {
  return [
    MERCATOR_RADIUS_M * radians(lon),
    MERCATOR_RADIUS_M * Math.log(Math.tan(Math.PI / 4 + radians(lat) / 2)),
  ];
}

/** 점이 닫힌 고리(마지막 점은 되풀이하지 않는다) 안에 있는가. 경위도를 평면으로 본다(도곽 크기에서는 충분하다). */
export function isInside([lon, lat]: LonLatPair, ring: readonly LonLatPair[]): boolean {
  let inside = false;
  for (let index = 0, before = ring.length - 1; index < ring.length; before = index, index += 1) {
    const [x1, y1] = ring[index]!;
    const [x2, y2] = ring[before]!;
    if (y1 > lat !== y2 > lat && lon < ((x2 - x1) * (lat - y1)) / (y2 - y1) + x1) inside = !inside;
  }
  return inside;
}

/** 모든 점을 담는 [서, 남, 동, 북]. 점이 없으면 null */
export function boundsOf(points: readonly LonLatPair[]): readonly [number, number, number, number] | null {
  if (points.length === 0) return null;
  const lons = points.map(([lon]) => lon);
  const lats = points.map(([, lat]) => lat);
  return [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)];
}

/** `point`를 가운데에 두고 둘레 `halfM` (m)을 담는 [서, 남, 동, 북] */
export function boundsAround(point: LonLatPair, halfM: number): readonly [number, number, number, number] {
  const [west, south] = moveBy(point, [-halfM, -halfM]);
  const [east, north] = moveBy(point, [halfM, halfM]);
  return [west, south, east, north];
}

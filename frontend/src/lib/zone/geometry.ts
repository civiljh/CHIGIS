/**
 * 화면에서 구역의 면적·둘레를 어림하고, 좌표로 사각형을 만든다.
 * 분석한 뒤에는 서버가 준 값을 쓰며 여기의 값은 "화면 계산값"일 뿐이다.
 */
import type { Bounds, LonLat, PolygonGeometry } from "@/lib/api";

// WGS84 타원체
const SEMI_MAJOR = 6_378_137;
const ECCENTRICITY_SQUARED = 0.00669437999014;
// 서버의 분석 좌표계(EPSG:5179)의 중앙 경선과 축척 계수. 같은 축척을 곱해야 서버 값과 맞는다.
const CENTRAL_MERIDIAN = 127.5;
const SCALE_ON_MERIDIAN = 0.9996;

const RADIANS = Math.PI / 180;
/** 그리기 도구(Terra Draw)는 좌표의 소수 자릿수를 9자리까지만 받는다. */
const COORDINATE_DIGITS = 8;

export interface ShapeSize {
  areaM2: number;
  perimeterM: number;
}

type Ring = PolygonGeometry["coordinates"][number];
type Point = readonly [number, number];

/** 이 위치에서 경도·위도 1°의 길이(m, EPSG:5179의 축척 포함) */
function metersPerDegree(at: LonLat): { x: number; y: number } {
  const phi = at.lat * RADIANS;
  const sine = Math.sin(phi);
  const w = 1 - ECCENTRICITY_SQUARED * sine * sine;
  const primeVertical = SEMI_MAJOR / Math.sqrt(w);
  const meridional = (primeVertical * (1 - ECCENTRICITY_SQUARED)) / w;
  const fromCentral = (at.lon - CENTRAL_MERIDIAN) * RADIANS * Math.cos(phi);
  const scale = SCALE_ON_MERIDIAN * (1 + (fromCentral * fromCentral) / 2);
  return { x: primeVertical * Math.cos(phi) * RADIANS * scale, y: meridional * RADIANS * scale };
}

export function boundsOf(geometry: PolygonGeometry): Bounds {
  let west = Number.POSITIVE_INFINITY;
  let south = Number.POSITIVE_INFINITY;
  let east = Number.NEGATIVE_INFINITY;
  let north = Number.NEGATIVE_INFINITY;
  for (const [lon, lat] of geometry.coordinates[0] ?? []) {
    west = Math.min(west, lon);
    south = Math.min(south, lat);
    east = Math.max(east, lon);
    north = Math.max(north, lat);
  }
  return [west, south, east, north];
}

function ringArea(ring: readonly Point[]): number {
  let doubled = 0;
  for (let index = 1; index < ring.length; index += 1) {
    const [x1, y1] = ring[index - 1]!;
    const [x2, y2] = ring[index]!;
    doubled += x1 * y2 - x2 * y1;
  }
  return Math.abs(doubled) / 2;
}

function ringLength(ring: readonly Point[]): number {
  let total = 0;
  for (let index = 1; index < ring.length; index += 1) {
    total += Math.hypot(ring[index]![0] - ring[index - 1]![0], ring[index]![1] - ring[index - 1]![1]);
  }
  return total;
}

/** 첫 고리의 면적에서 구멍을 빼고, 둘레는 모든 고리를 더한다(서버와 같다). */
export function measurePolygon(geometry: PolygonGeometry): ShapeSize {
  const [west, south, east, north] = boundsOf(geometry);
  const origin = { lon: (west + east) / 2, lat: (south + north) / 2 };
  const unit = metersPerDegree(origin);
  const flatten = (ring: Ring): Point[] =>
    ring.map(([lon, lat]) => [(lon - origin.lon) * unit.x, (lat - origin.lat) * unit.y]);

  let areaM2 = 0;
  let perimeterM = 0;
  geometry.coordinates.forEach((ring, index) => {
    const flat = flatten(ring);
    areaM2 += index === 0 ? ringArea(flat) : -ringArea(flat);
    perimeterM += ringLength(flat);
  });
  return { areaM2, perimeterM };
}

export const roundCoordinate = (value: number): number => Number(value.toFixed(COORDINATE_DIGITS));

/** 가운데 좌표에서 가로(동서)·세로(남북)를 m로 잰 사각형. 길이는 서버 좌표계 기준이다. */
export function rectangleAround(center: LonLat, widthM: number, heightM: number): PolygonGeometry {
  const unit = metersPerDegree(center);
  const west = roundCoordinate(center.lon - widthM / 2 / unit.x);
  const east = roundCoordinate(center.lon + widthM / 2 / unit.x);
  const south = roundCoordinate(center.lat - heightM / 2 / unit.y);
  const north = roundCoordinate(center.lat + heightM / 2 / unit.y);
  return {
    type: "Polygon",
    coordinates: [
      [
        [west, south],
        [east, south],
        [east, north],
        [west, north],
        [west, south],
      ],
    ],
  };
}

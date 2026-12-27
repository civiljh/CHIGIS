/**
 * 분석 격자(EPSG:5179의 100m 배수, ADR-0002)를 화면에서 구한다. 타일의 칸에는 번호가 없고 타일 경계에서
 * 잘리므로, 누른 칸의 테두리는 받은 도형이 아니라 이 계산으로 그린다.
 * 횡축 메르카토르(GRS80, 중앙 경선 127.5°, 원점 위도 38°)의 크뤼거 급수이며 pyproj와 1mm 안에서 맞는다.
 */
import type { LonLatPair } from "@/lib/api/georef";

const A = 6_378_137;
const F = 1 / 298.257222101;
const K0 = 0.9996;
const LON0 = 127.5;
const LAT0 = 38;
const FALSE_EASTING = 1_000_000;
const FALSE_NORTHING = 2_000_000;

const n = F / (2 - F);
const RADIUS = (A / (1 + n)) * (1 + n ** 2 / 4 + n ** 4 / 64);
const ALPHA = [n / 2 - (2 * n ** 2) / 3 + (5 * n ** 3) / 16, (13 * n ** 2) / 48 - (3 * n ** 3) / 5, (61 * n ** 3) / 240];
const BETA = [n / 2 - (2 * n ** 2) / 3 + (37 * n ** 3) / 96, n ** 2 / 48 + n ** 3 / 15, (17 * n ** 3) / 480];
const DELTA = [2 * n - (2 * n ** 2) / 3 - 2 * n ** 3, (7 * n ** 2) / 3 - (8 * n ** 3) / 5, (56 * n ** 3) / 15];
const RAD = Math.PI / 180;

/** 적도에서 원점 위도까지의 자오선 길이(축척 전) */
function conformal(latitude: number): number {
  const s = (2 * Math.sqrt(n)) / (1 + n);
  return Math.sinh(Math.atanh(Math.sin(latitude)) - s * Math.atanh(s * Math.sin(latitude)));
}

const originXi = Math.atan(conformal(LAT0 * RAD));
const ORIGIN_NORTHING = RADIUS * (originXi + ALPHA.reduce((sum, a, j) => sum + a * Math.sin(2 * (j + 1) * originXi), 0));

export function toAnalysis([lon, lat]: LonLatPair): readonly [easting: number, northing: number] {
  const t = conformal(lat * RAD);
  const dLon = (lon - LON0) * RAD;
  const xi = Math.atan(t / Math.cos(dLon));
  const eta = Math.atanh(Math.sin(dLon) / Math.sqrt(1 + t * t));
  let x = eta;
  let y = xi;
  ALPHA.forEach((a, j) => {
    const k = 2 * (j + 1);
    x += a * Math.cos(k * xi) * Math.sinh(k * eta);
    y += a * Math.sin(k * xi) * Math.cosh(k * eta);
  });
  return [FALSE_EASTING + K0 * RADIUS * x, FALSE_NORTHING + K0 * (RADIUS * y - ORIGIN_NORTHING)];
}

export function toLonLat(easting: number, northing: number): LonLatPair {
  const xi = (northing - FALSE_NORTHING) / (K0 * RADIUS) + ORIGIN_NORTHING / RADIUS;
  const eta = (easting - FALSE_EASTING) / (K0 * RADIUS);
  let xiPrime = xi;
  let etaPrime = eta;
  BETA.forEach((b, j) => {
    const k = 2 * (j + 1);
    xiPrime -= b * Math.sin(k * xi) * Math.cosh(k * eta);
    etaPrime -= b * Math.cos(k * xi) * Math.sinh(k * eta);
  });
  const chi = Math.asin(Math.sin(xiPrime) / Math.cosh(etaPrime));
  const lat = DELTA.reduce((sum, d, j) => sum + d * Math.sin(2 * (j + 1) * chi), chi);
  const lon = LON0 * RAD + Math.atan2(Math.sinh(etaPrime), Math.cos(xiPrime));
  return [lon / RAD, lat / RAD];
}

export interface Cell {
  /** 왼쪽 아래 모서리(EPSG:5179, m) */
  easting: number;
  northing: number;
  center: LonLatPair;
  /** 닫힌 테두리(5점) */
  ring: readonly LonLatPair[];
}

export function cellAt(position: LonLatPair, size: number = 100): Cell {
  const [x, y] = toAnalysis(position);
  const easting = Math.floor(x / size) * size;
  const northing = Math.floor(y / size) * size;
  const corner = (dx: number, dy: number): LonLatPair => toLonLat(easting + dx * size, northing + dy * size);
  return {
    easting,
    northing,
    center: corner(0.5, 0.5),
    ring: [corner(0, 0), corner(1, 0), corner(1, 1), corner(0, 1), corner(0, 0)],
  };
}

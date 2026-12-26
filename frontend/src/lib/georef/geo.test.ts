import { describe, expect, it } from "vitest";
import { ARROW_SCALE, arrowLines, arrowOf } from "./arrows";
import {
  boundsAround,
  boundsOf,
  distanceBetween,
  isInside,
  lengthOf,
  METERS_PER_DEGREE_LAT,
  METERS_PER_DEGREE_LON_EQUATOR,
  moveBy,
  offsetBetween,
  webMercator,
} from "./geo";
import { GRADE_COLORS, gradeOf, gradeRange, GRADES } from "./grades";

const GYEONGJU = 35.85;

/** WGS84 타원체에서 1°의 길이(m). 화면의 근사가 얼마나 벗어나는지 잰다. */
function wgs84Degree(lat: number): { lon: number; lat: number } {
  const a = 6_378_137;
  const e2 = 0.00669437999014;
  const phi = (lat * Math.PI) / 180;
  const w = 1 - e2 * Math.sin(phi) ** 2;
  return {
    lon: (Math.PI / 180) * (a / Math.sqrt(w)) * Math.cos(phi),
    lat: (Math.PI / 180) * ((a * (1 - e2)) / w ** 1.5),
  };
}

describe("경위도와 m", () => {
  it("1°는 경도 111,320m × cos(위도), 위도 110,950m이고 경주에서 0.12% 안쪽이다", () => {
    const truth = wgs84Degree(GYEONGJU);
    const lon = METERS_PER_DEGREE_LON_EQUATOR * Math.cos((GYEONGJU * Math.PI) / 180);
    expect(Math.abs(lon - truth.lon) / truth.lon).toBeLessThan(0.0012);
    expect(Math.abs(METERS_PER_DEGREE_LAT - truth.lat) / truth.lat).toBeLessThan(0.0001);
  });

  it("동서남북의 부호와 크기", () => {
    const from = [129.2, GYEONGJU] as const;
    const [east, north] = offsetBetween(from, [129.201, GYEONGJU + 0.001]);
    expect(east).toBeCloseTo(90.23, 1);
    expect(north).toBeCloseTo(110.95, 2);
    const [west, south] = offsetBetween(from, [129.199, GYEONGJU - 0.001]);
    expect(west).toBeCloseTo(-east, 6);
    expect(south).toBeCloseTo(-north, 6);
    expect(lengthOf([30, 40])).toBe(50);
    expect(distanceBetween(from, moveBy(from, [30, 40]))).toBeCloseTo(50, 6);
  });

  it("웹 메르카토르(EPSG:3857)", () => {
    const [x, y] = webMercator([129, 36]);
    expect(x).toBeCloseTo(14_360_214.312, 3);
    expect(y).toBeCloseTo(4_300_621.372, 3);
    expect(webMercator([0, 0])).toEqual([0, expect.closeTo(0, 6)]);
  });

  it("도곽 안인지와 담는 범위", () => {
    const ring = [
      [129, 36],
      [129.25, 36],
      [129.25, 35.8333],
      [129, 35.8333],
    ] as const;
    expect(isInside([129.1, 35.9], ring)).toBe(true);
    expect(isInside([129.3, 35.9], ring)).toBe(false);
    expect(isInside([129.1, 36.1], ring)).toBe(false);
    expect(isInside([129.1, 35.9], [])).toBe(false);
    expect(boundsOf(ring)).toEqual([129, 35.8333, 129.25, 36]);
    expect(boundsOf([])).toBeNull();
    const [west, south, east, north] = boundsAround([129.2, GYEONGJU], 300);
    expect(distanceBetween([west, GYEONGJU], [east, GYEONGJU])).toBeCloseTo(600, 0);
    expect(distanceBetween([129.2, south], [129.2, north])).toBeCloseTo(600, 6);
  });
});

describe("화살표", () => {
  const start = [129.2, GYEONGJU] as const;
  const directions = [
    ["동", [10, 0], 1, 0],
    ["서", [-10, 0], -1, 0],
    ["남", [0, -10], 0, -1],
    ["북", [0, 10], 0, 1],
  ] as const;

  it.each(directions)("%s쪽 어긋남은 그쪽으로 20배 간다", (_, offset, east, north) => {
    const arrow = arrowOf(start, offset)!;
    const [dx, dy] = offsetBetween(start, arrow.tip);
    expect(dx).toBeCloseTo(east * 10 * ARROW_SCALE, 6);
    expect(dy).toBeCloseTo(north * 10 * ARROW_SCALE, 6);
    expect(arrow.start).toEqual(start);
    // 머리의 끝은 화살 끝에서 뒤로 30% (최대 180m), 양쪽으로 30° 벌어진다.
    for (const barb of arrow.barbs) {
      expect(distanceBetween(arrow.tip, barb)).toBeCloseTo(60, 0);
      const [bx, by] = offsetBetween(start, barb);
      expect((bx * east + by * north) / (10 * ARROW_SCALE)).toBeLessThan(1);
    }
    expect(arrowLines(arrow)).toEqual([
      [start, arrow.tip],
      [arrow.barbs[0], arrow.tip, arrow.barbs[1]],
    ]);
  });

  it("긴 화살의 머리는 180m까지이고 길이가 없으면 그리지 않는다", () => {
    const long = arrowOf(start, [100, 0])!;
    expect(distanceBetween(long.tip, long.barbs[0])).toBeCloseTo(180, 0);
    expect(arrowOf(start, [0, 0])).toBeNull();
    expect(arrowOf(start, [Number.NaN, 0])).toBeNull();
  });
});

describe("오차 지도의 등급", () => {
  it.each([
    [0, 0],
    [9.99, 0],
    [10, 1],
    [19.99, 1],
    [20, 2],
    [30, 3],
    [39.99, 3],
    [40, 4],
    [500, 4],
  ])("%sm는 %s등급(경계값은 위 등급)", (meters, grade) => {
    expect(gradeOf(meters)).toBe(grade);
  });

  it("등급의 끝과 색", () => {
    expect(GRADES.map(gradeRange)).toEqual([
      { from: null, to: 10 },
      { from: 10, to: 20 },
      { from: 20, to: 30 },
      { from: 30, to: 40 },
      { from: 40, to: null },
    ]);
    expect(GRADE_COLORS).toEqual(["#a9bb62", "#8ba044", "#6c822b", "#4f6418", "#344608"]);
  });
});

import { describe, expect, it } from "vitest";
import type { PolygonGeometry } from "@/lib/api";
import { boundsOf, measurePolygon, rectangleAround } from "@/lib/zone/geometry";

type Ring = [number, number][];

function polygon(...rings: Ring[]): PolygonGeometry {
  return { type: "Polygon", coordinates: rings };
}

/**
 * 기준값은 서버와 같은 방식(EPSG:4326 → 5179, 0.0009°로 변 나누기)으로 pyproj·shapely가 계산한 값이다.
 * 화면 계산은 지구를 평면으로 펴는 근사라 0.05% 안에서 같으면 된다(요구 기준은 0.5%).
 */
const REFERENCE: { name: string; rings: Ring[]; area: number; perimeter: number }[] = [
  {
    name: "한 변이 300m인 정사각형(5179 기준)",
    rings: [
      [
        [129.217310762, 35.83337192],
        [129.220630902, 35.833324419],
        [129.220689294, 35.836028054],
        [129.217369042, 35.83607556],
        [129.217310762, 35.83337192],
      ],
    ],
    area: 90000.02,
    perimeter: 1200.0,
  },
  {
    name: "구멍 없는 오목한 ㄴ자 모양",
    rings: [
      [
        [129.21, 35.83],
        [129.22, 35.83],
        [129.22, 35.834],
        [129.214, 35.834],
        [129.214, 35.84],
        [129.21, 35.84],
        [129.21, 35.83],
      ],
    ],
    area: 641474.26,
    perimeter: 4025.76,
  },
  {
    name: "수 km 크기의 비뚤어진 사각형",
    rings: [
      [
        [129.15, 35.8],
        [129.25, 35.81],
        [129.24, 35.87],
        [129.17, 35.86],
        [129.15, 35.8],
      ],
    ],
    area: 50616327.93,
    perimeter: 29138.67,
  },
  {
    name: "동해안 쪽 모양",
    rings: [
      [
        [129.495, 35.795],
        [129.505, 35.796],
        [129.504, 35.802],
        [129.496, 35.801],
        [129.495, 35.795],
      ],
    ],
    area: 541597.74,
    perimeter: 2986.01,
  },
  {
    name: "북서쪽 끝",
    rings: [
      [
        [128.99, 36.04],
        [129.0, 36.04],
        [129.0, 36.05],
        [128.99, 36.05],
        [128.99, 36.04],
      ],
    ],
    area: 999533.11,
    perimeter: 4020.74,
  },
  {
    name: "구멍이 있는 모양",
    rings: [
      [
        [129.2, 35.8],
        [129.21, 35.8],
        [129.21, 35.81],
        [129.2, 35.81],
        [129.2, 35.8],
      ],
      [
        [129.203, 35.803],
        [129.203, 35.807],
        [129.207, 35.807],
        [129.207, 35.803],
        [129.203, 35.803],
      ],
    ],
    area: 842231.08,
    perimeter: 5636.93,
  },
];

const within = (value: number, expected: number, ratio: number) =>
  expect(Math.abs(value - expected) / expected).toBeLessThanOrEqual(ratio);

describe("화면 면적과 둘레", () => {
  it.each(REFERENCE)("$name: 서버 좌표계의 값과 0.05% 안에서 같다", ({ rings, area, perimeter }) => {
    const size = measurePolygon(polygon(...rings));

    within(size.areaM2, area, 0.0005);
    within(size.perimeterM, perimeter, 0.0005);
  });

  it("꼭짓점을 도는 방향이 반대여도 같다", () => {
    const [ring] = REFERENCE[1]!.rings;

    const forward = measurePolygon(polygon(ring!));
    const backward = measurePolygon(polygon([...ring!].reverse()));

    expect(backward.areaM2).toBeCloseTo(forward.areaM2, 6);
    expect(backward.perimeterM).toBeCloseTo(forward.perimeterM, 6);
  });
});

describe("좌표로 사각형 만들기", () => {
  const center = { lon: 129.219, lat: 35.8347 };

  it("가로·세로가 그대로 면적과 둘레가 된다", () => {
    const size = measurePolygon(rectangleAround(center, 300, 200));

    within(size.areaM2, 60_000, 0.0001);
    within(size.perimeterM, 1000, 0.0001);
  });

  it("닫힌 고리 하나이고 반시계 방향이며 가운데가 넣은 좌표다", () => {
    const { type, coordinates } = rectangleAround(center, 400, 100);

    expect(type).toBe("Polygon");
    expect(coordinates).toHaveLength(1);
    const ring = coordinates[0]!;
    expect(ring).toHaveLength(5);
    expect(ring[4]).toEqual(ring[0]);
    const [sw, se, ne, nw] = ring;
    // 남서 → 남동 → 북동 → 북서
    expect(se![0]).toBeGreaterThan(sw![0]);
    expect(se![1]).toBe(sw![1]);
    expect(ne![1]).toBeGreaterThan(se![1]);
    expect(nw![0]).toBe(sw![0]);
    expect((sw![0] + ne![0]) / 2).toBeCloseTo(center.lon, 7);
    expect((sw![1] + ne![1]) / 2).toBeCloseTo(center.lat, 7);
  });

  it("좌표는 소수 8자리까지다(그리기 도구가 받을 수 있는 자릿수)", () => {
    for (const position of rectangleAround(center, 333.3, 77.7).coordinates[0]!) {
      for (const value of position) expect(value).toBe(Number(value.toFixed(8)));
    }
  });

  it("지도에 맞출 범위를 준다", () => {
    expect(boundsOf(polygon(...REFERENCE[0]!.rings))).toEqual([
      129.217310762, 35.833324419, 129.220689294, 35.83607556,
    ]);
  });
});

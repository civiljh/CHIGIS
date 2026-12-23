import { describe, expect, it } from "vitest";
import { MAP_PICTURE, pictureBounds, scaleBar } from "./map-picture";

describe("지도 그림의 크기", () => {
  it("680×440을 두 배 화소로 그리고 줌 16까지만 확대한다", () => {
    expect(MAP_PICTURE).toMatchObject({ width: 680, height: 440, pixelRatio: 2, maxZoom: 16 });
  });
});

describe("지도 그림의 범위", () => {
  it("구역의 둘레 상자에 분석한 주변 거리만큼 더한다", () => {
    const [[west, south], [east, north]] = pictureBounds([129.3, 35.9, 129.303, 35.902], 500);

    // 위도 1도는 약 111.32km, 경도 1도는 그 값에 cos(위도)를 곱한 거리다.
    const latitude = 500 / 111_320;
    const longitude = latitude / Math.cos((35.901 * Math.PI) / 180);
    expect(west).toBeCloseTo(129.3 - longitude, 7);
    expect(south).toBeCloseTo(35.9 - latitude, 7);
    expect(east).toBeCloseTo(129.303 + longitude, 7);
    expect(north).toBeCloseTo(35.902 + latitude, 7);
  });

  it("주변 거리가 0이면 구역의 둘레 상자 그대로다", () => {
    expect(pictureBounds([129.3, 35.9, 129.303, 35.902], 0)).toEqual([
      [129.3, 35.9],
      [129.303, 35.902],
    ]);
  });
});

describe("축척 막대", () => {
  /** 그림 너비에 대한 비율을 화면 화소로 되돌린다. */
  const pixels = (percent: number) => (percent / 100) * MAP_PICTURE.width;

  it.each([
    [1, "1m"],
    [155, "100m"],
    [199.9, "100m"],
    [200, "200m"],
    [499, "200m"],
    [500, "500m"],
    [999.9, "500m"],
    [1000, "1km"],
    [2300, "2km"],
    [5400, "5km"],
    [12_000, "10km"],
  ])("가장 긴 막대가 %f m일 때 1·2·5 단위의 %s를 쓴다", (metersAtMax, label) => {
    const bar = scaleBar(metersAtMax);

    expect(bar.label).toBe(label);
  });

  it("막대의 길이는 적은 거리에 비례하고 그림 너비에 대한 비율이다", () => {
    const bar = scaleBar(155);

    expect(pixels(bar.percent)).toBeCloseTo((MAP_PICTURE.scaleMaxWidth * 100) / 155, 6);
    expect(pixels(scaleBar(200).percent)).toBeCloseTo(MAP_PICTURE.scaleMaxWidth, 6);
  });

  it.each([0, -5, Number.NaN, Number.POSITIVE_INFINITY])("거리를 알 수 없으면(%f) 막대를 만들지 않고 예외를 낸다", (value) => {
    expect(() => scaleBar(value)).toThrow(RangeError);
  });
});

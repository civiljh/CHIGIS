import { describe, expect, it } from "vitest";
import { dotPattern, hatchPattern, PATTERN_PIXEL_RATIO, type PatternImage } from "@/lib/map/patterns";
import { UNCERTAINTY_DOTS } from "@/lib/metrics";

function pixel(image: PatternImage, x: number, y: number): [number, number, number, number] {
  const offset = (y * image.width + x) * 4;
  const [r, g, b, a] = image.data.slice(offset, offset + 4);
  return [r!, g!, b!, a!];
}

describe("dotPattern(불확실성의 점무늬)", () => {
  const dark = dotPattern(UNCERTAINTY_DOTS.dark);

  it("범례와 같은 간격과 지름으로, 화면 두 배 해상도의 무늬를 만든다", () => {
    const size = UNCERTAINTY_DOTS.spacingPx * PATTERN_PIXEL_RATIO;
    expect([dark.width, dark.height]).toEqual([size, size]);
    expect(dark.data).toHaveLength(size * size * 4);
  });

  it("가운데에는 지정한 색, 네 귀퉁이는 완전히 투명하다", () => {
    const middle = dark.width / 2;
    expect(pixel(dark, middle, middle)).toEqual([27, 38, 43, Math.round(0.6 * 255)]);
    for (const [x, y] of [
      [0, 0],
      [dark.width - 1, 0],
      [0, dark.height - 1],
      [dark.width - 1, dark.height - 1],
    ] as const) {
      expect(pixel(dark, x, y)[3]).toBe(0);
    }
  });

  it("점의 지름만큼만 칠한다(가장자리는 옅게)", () => {
    const radius = (UNCERTAINTY_DOTS.diameterPx * PATTERN_PIXEL_RATIO) / 2;
    let coverage = 0;
    for (let y = 0; y < dark.height; y += 1) {
      for (let x = 0; x < dark.width; x += 1) coverage += pixel(dark, x, y)[3] / Math.round(0.6 * 255);
    }
    expect(coverage).toBeGreaterThan(Math.PI * radius * radius * 0.85);
    expect(coverage).toBeLessThan(Math.PI * radius * radius * 1.15);
  });

  it("밝은 점은 흰색이다", () => {
    const light = dotPattern(UNCERTAINTY_DOTS.light);
    const middle = light.width / 2;
    expect(pixel(light, middle, middle)).toEqual([255, 255, 255, Math.round(0.75 * 255)]);
  });

  it("알 수 없는 색 표기는 조용히 검게 그리지 않고 오류를 낸다", () => {
    expect(() => dotPattern("tomato")).toThrow(RangeError);
  });
});

describe("hatchPattern(분석하지 않은 수면의 빗금)", () => {
  const hatch = hatchPattern();

  it("가로·세로로 이어 붙여도 끊기지 않는다", () => {
    for (let y = 0; y < hatch.height; y += 1) {
      for (let x = 0; x < hatch.width; x += 1) {
        expect(pixel(hatch, x, y)).toEqual(pixel(hatch, (x + hatch.width / 2) % hatch.width, y));
        expect(pixel(hatch, x, y)).toEqual(pixel(hatch, x, (y + hatch.height / 2) % hatch.height));
      }
    }
  });

  it("회색 바탕 위에 더 어두운 빗금이 있다", () => {
    const colors = new Set<string>();
    for (let y = 0; y < hatch.height; y += 1) {
      for (let x = 0; x < hatch.width; x += 1) colors.add(pixel(hatch, x, y).join(","));
    }
    expect(colors.size).toBe(2);
    for (const color of colors) expect(Number(color.split(",")[3])).toBeGreaterThan(0);
  });
});

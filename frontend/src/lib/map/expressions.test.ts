import { createExpression, latest, Color } from "@maplibre/maplibre-gl-style-spec";
import { describe, expect, it } from "vitest";
import type { LevelClass } from "@/lib/api";
import { classColorExpression, continuousColorExpression } from "@/lib/map/expressions";
import { PALETTES } from "@/lib/metrics";

/** 시험용 경계. 실제 값은 분석 정보에서 온다. */
const RISK: readonly LevelClass[] = [
  { level: 1, label: "매우 낮음", min: 0, max: 35 },
  { level: 2, label: "낮음", min: 35, max: 65 },
  { level: 3, label: "보통", min: 65, max: 85 },
  { level: 4, label: "높음", min: 85, max: 95 },
  { level: 5, label: "매우 높음", min: 95, max: 100 },
];

/** MapLibre가 실제로 쓰는 식 해석기로 값을 계산한다. */
function colorAt(expression: unknown, properties: Record<string, unknown>): string {
  const spec = latest["paint_fill"]["fill-color"] as Parameters<typeof createExpression>[2];
  const compiled = createExpression(expression, "paint.fill-color", spec);
  if (compiled.result !== "success") {
    throw new Error(compiled.value.map((error) => error.message).join(", "));
  }
  const value = compiled.value.evaluate({ zoom: 10 }, { type: 3, properties }) as Color;
  return value.toString();
}

const hex = (color: string): string => (Color.parse(color) as Color).toString();
const palette = PALETTES.risk;

describe("classColorExpression(5단계)", () => {
  const expression = classColorExpression("risk", RISK, palette);

  it.each([
    [0, 0],
    [34, 0],
    [35, 1],
    [64, 1],
    [65, 2],
    [84, 2],
    [85, 3],
    [94, 3],
    [95, 4],
    [100, 4],
  ])("점수 %i는 %i번째 색이다. 경계값은 위 등급에 속한다", (score, index) => {
    expect(colorAt(expression, { risk: score })).toBe(hex(palette[index]!));
  });

  it("값이 없는 격자는 칠하지 않는다(가장 낮은 색으로 보이면 안 된다)", () => {
    expect(colorAt(expression, {})).toBe(hex("rgba(0, 0, 0, 0)"));
  });

  it("등급의 순서가 뒤섞여 들어와도 점수 순으로 나눈다", () => {
    const shuffled = classColorExpression("risk", [...RISK].reverse(), palette);
    expect(colorAt(shuffled, { risk: 95 })).toBe(hex(palette[4]));
    expect(colorAt(shuffled, { risk: 34 })).toBe(hex(palette[0]));
  });
});

describe("continuousColorExpression(연속)", () => {
  const expression = continuousColorExpression("tomb", RISK, palette);

  it.each([
    [17.5, 0],
    [50, 1],
    [75, 2],
    [90, 3],
    [97.5, 4],
  ])("각 등급의 가운데 값 %f에서는 %i번째 색이다", (score, index) => {
    expect(colorAt(expression, { tomb: score })).toBe(hex(palette[index]!));
  });

  it("가운데 값 사이는 두 색을 섞고, 바깥은 끝 색을 쓴다", () => {
    const between = colorAt(expression, { tomb: 34 });
    expect(between).not.toBe(hex(palette[0]));
    expect(between).not.toBe(hex(palette[1]));
    expect(colorAt(expression, { tomb: 0 })).toBe(hex(palette[0]));
    expect(colorAt(expression, { tomb: 100 })).toBe(hex(palette[4]));
    // 연속에서는 34와 35의 색이 거의 같다.
    expect(colorAt(expression, { tomb: 34 })).not.toBe(colorAt(expression, { tomb: 45 }));
  });

  it("값이 없는 격자는 칠하지 않는다", () => {
    expect(colorAt(expression, { risk: 90 })).toBe(hex("rgba(0, 0, 0, 0)"));
  });
});

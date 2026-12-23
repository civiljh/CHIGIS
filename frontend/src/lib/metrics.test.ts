import { describe, expect, it } from "vitest";
import type { LevelClass, Meta, Metric, MetricKey } from "@/lib/api";
import { PALETTES, UNCERTAINTY_DOTS, classOf, metricOf, rangeLabel } from "@/lib/metrics";

const LABELS = ["매우 낮음", "낮음", "보통", "높음", "매우 높음"] as const;

/** 서버가 주는 형식(docs/API.md 3장). 경계값은 시험용이며 코드에는 넣지 않는다. */
function classesFrom(bounds: readonly [number, number, number, number]): LevelClass[] {
  const edges = [0, ...bounds, 100];
  return LABELS.map((label, index) => ({
    level: (index + 1) as LevelClass["level"],
    label,
    min: edges[index] ?? 0,
    max: edges[index + 1] ?? 100,
  }));
}

const RISK = classesFrom([35, 65, 85, 95]);
const CONFIDENCE = classesFrom([20, 40, 60, 80]);
const UNCERTAINTY = classesFrom([5, 10, 20, 30]);

describe("색", () => {
  it("지표마다 매우 낮음에서 매우 높음까지 다섯 색이며 정해진 값을 쓴다", () => {
    expect(PALETTES.risk).toEqual(["#f9c79d", "#f29a67", "#e16639", "#b93c27", "#82241e"]);
    expect(PALETTES.confidence).toEqual(["#afdbe9", "#77bfd7", "#419dbf", "#1c779d", "#0d5073"]);
    expect(PALETTES.uncertainty).toEqual(["#eec3e4", "#da9ad0", "#bf6fba", "#98499b", "#6a2c72"]);
    expect(Object.keys(PALETTES).sort()).toEqual(["confidence", "risk", "uncertainty"]);
  });

  it("점무늬는 밝은 등급의 진한 점과 어두운 등급의 밝은 점, 간격과 지름을 함께 정한다", () => {
    expect(UNCERTAINTY_DOTS.dark).not.toBe(UNCERTAINTY_DOTS.light);
    expect(UNCERTAINTY_DOTS.diameterPx).toBeGreaterThan(0);
    expect(UNCERTAINTY_DOTS.spacingPx).toBeGreaterThan(UNCERTAINTY_DOTS.diameterPx);
    // 캔버스와 CSS에서 모두 쓰는 색 표기
    for (const color of [UNCERTAINTY_DOTS.dark, UNCERTAINTY_DOTS.light]) {
      expect(color).toMatch(/^(#[0-9a-f]{6}([0-9a-f]{2})?|rgba?\([0-9., ]+\))$/);
    }
  });
});

describe("classOf", () => {
  it.each([
    [0, 1],
    [34.9, 1],
    [35, 2],
    [64.9, 2],
    [65, 3],
    [84.9, 3],
    [85, 4],
    [94.9, 4],
    [95, 5],
    [100, 5],
  ])("위험도 %s점은 %s등급이다(경계값은 위 등급)", (score, level) => {
    expect(classOf(score, RISK).level).toBe(level);
  });

  it.each([
    [19.9, 1],
    [20, 2],
    [39.9, 2],
    [40, 3],
    [59.9, 3],
    [60, 4],
    [79.9, 4],
    [80, 5],
  ])("신뢰도 %s점은 %s등급이다", (score, level) => {
    expect(classOf(score, CONFIDENCE).level).toBe(level);
  });

  it.each([
    [4.9, 1],
    [5, 2],
    [9.9, 2],
    [10, 3],
    [19.9, 3],
    [20, 4],
    [29.9, 4],
    [30, 5],
  ])("불확실성 %s점은 %s등급이다", (score, level) => {
    expect(classOf(score, UNCERTAINTY).level).toBe(level);
  });

  it("서버가 준 경계를 그대로 쓴다(코드에 정해 둔 값이 없다)", () => {
    const other = classesFrom([10, 20, 30, 40]);
    expect(classOf(35, other).level).toBe(4);
    expect(classOf(35, RISK).level).toBe(2);
  });

  it("목록 순서가 달라도 같은 등급을 고른다", () => {
    expect(classOf(70, [...RISK].reverse()).level).toBe(3);
  });

  it.each([Number.NaN, Number.POSITIVE_INFINITY, -0.1, 100.1])("%s점은 등급이 없어 예외를 낸다", (score) => {
    expect(() => classOf(score, RISK)).toThrow(RangeError);
  });

  it("등급 목록이 비어 있으면 예외를 낸다", () => {
    expect(() => classOf(10, [])).toThrow(RangeError);
  });
});

describe("rangeLabel", () => {
  it("첫 등급은 '미만', 마지막 등급은 '이상', 사이는 두 경계를 잇는다", () => {
    expect(RISK.map((item) => rangeLabel(item, RISK))).toEqual([
      "35 미만",
      "35–65",
      "65–85",
      "85–95",
      "95 이상",
    ]);
    expect(CONFIDENCE.map((item) => rangeLabel(item, CONFIDENCE))).toEqual([
      "20 미만",
      "20–40",
      "40–60",
      "60–80",
      "80 이상",
    ]);
    expect(UNCERTAINTY.map((item) => rangeLabel(item, UNCERTAINTY))).toEqual([
      "5 미만",
      "5–10",
      "10–20",
      "20–30",
      "30 이상",
    ]);
  });

  it("목록 순서가 달라도 첫 등급과 마지막 등급을 가려낸다", () => {
    const reversed = [...RISK].reverse();
    expect(reversed.map((item) => rangeLabel(item, reversed))).toEqual([
      "95 이상",
      "85–95",
      "65–85",
      "35–65",
      "35 미만",
    ]);
  });
});

describe("metricOf", () => {
  const metric = (key: MetricKey): Metric => ({ key, name: key, description: "", classes: RISK });
  const meta = { metrics: [metric("risk"), metric("confidence"), metric("uncertainty")] } as unknown as Meta;

  it("키에 맞는 지표를 돌려준다", () => {
    expect(metricOf(meta, "confidence").key).toBe("confidence");
    expect(metricOf(meta, "uncertainty").key).toBe("uncertainty");
  });

  it("없는 지표는 예외를 낸다", () => {
    const partial = { metrics: [metric("risk")] } as unknown as Meta;
    expect(() => metricOf(partial, "confidence")).toThrow(/confidence/);
  });
});

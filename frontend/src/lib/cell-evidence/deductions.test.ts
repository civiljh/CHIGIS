import { describe, expect, it } from "vitest";
import type { Deduction } from "@/lib/api";
import { deductionBreakdown } from "@/lib/cell-evidence/deductions";
import { makeCell } from "@/test-utils/api-fixtures";

const item = (key: string, points: number, scope: "city" | "cell" = "cell"): Deduction => ({
  key,
  label: `${key} 이유`,
  points,
  scope,
});

const summary = (score: number, deductions: readonly Deduction[]) => {
  const result = deductionBreakdown(score, deductions);
  return {
    consistent: result.consistent,
    groups: result.groups.map((group) => ({
      scope: group.scope,
      steps: group.steps.map((step) => [step.key, step.points, step.remaining]),
    })),
    unused: result.unused.map((entry) => entry.key),
  };
};

describe("deductionBreakdown", () => {
  it("시 전체 다음 격자 순으로, 묶음 안에서는 큰 감점부터 100점에서 빼 나간다", () => {
    const { confidence } = makeCell();

    expect(summary(confidence.score, confidence.deductions)).toEqual({
      consistent: true,
      groups: [
        { scope: "city", steps: [["survey_history", 15, 85], ["geology", 10, 75], ["history_map", 5, 70]] },
        { scope: "cell", steps: [["built", 3, 67], ["tree", 0.6, 66.4]] },
      ],
      unused: ["distance"],
    });
  });

  it("서버 순서가 크기순이 아니어도 다시 정렬하고, 같은 값은 서버 순서를 지킨다", () => {
    const { groups } = summary(72, [item("small", 1), item("twinA", 5), item("twinB", 5), item("big", 10, "city"), item("mid", 7, "city")]);

    expect(groups).toEqual([
      { scope: "city", steps: [["big", 10, 90], ["mid", 7, 83]] },
      { scope: "cell", steps: [["twinA", 5, 78], ["twinB", 5, 73], ["small", 1, 72]] },
    ]);
  });

  it("소수 감점도 부동소수점 오차 없이 뺀다", () => {
    const result = summary(55.3, [
      item("a", 15, "city"),
      item("b", 10, "city"),
      item("c", 5, "city"),
      item("d", 9.4),
      item("e", 5.3),
    ]);

    expect(result.consistent).toBe(true);
    expect(result.groups.at(-1)?.steps.at(-1)).toEqual(["e", 5.3, 55.3]);
  });

  it("감점의 합이 100 − 점수와 다르면 남은 점수를 만들지 않는다(틀린 과정을 보이지 않는다)", () => {
    const { confidence } = makeCell();

    const result = deductionBreakdown(70, confidence.deductions);

    expect(result.consistent).toBe(false);
    expect(result.groups.flatMap((group) => group.steps).map((step) => step.remaining)).toEqual([
      null, null, null, null, null,
    ]);
    expect(result.groups.map((group) => group.scope)).toEqual(["city", "cell"]);
  });

  it("0.1 차이도 어긋난 것으로 본다", () => {
    expect(deductionBreakdown(66.5, makeCell().confidence.deductions).consistent).toBe(false);
  });

  it("감점이 하나도 없으면 100점이고 묶음이 비어 있다", () => {
    expect(summary(100, [item("a", 0, "city"), item("b", 0)])).toEqual({
      consistent: true,
      groups: [],
      unused: ["a", "b"],
    });
  });
});

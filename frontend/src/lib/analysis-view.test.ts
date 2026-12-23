import { describe, expect, it } from "vitest";
import { viewSpecOf, type AnalysisView } from "@/lib/analysis-view";

const view = (kind: AnalysisView["kind"]): AnalysisView => ({ kind, heritageType: "buddhist" });

describe("viewSpecOf", () => {
  it.each([
    ["risk", "risk", "risk"],
    ["type", "buddhist", "risk"],
    ["environment", "environment", "risk"],
    ["confidence", "confidence", "confidence"],
    ["uncertainty", "uncertainty", "uncertainty"],
  ] as const)("%s는 타일의 %s 값을 %s의 경계와 색으로 그린다", (kind, property, metric) => {
    expect(viewSpecOf(view(kind))).toMatchObject({ property, metric });
  });

  it("유형별 위험도는 고른 유형의 값을 쓴다", () => {
    expect(viewSpecOf({ kind: "type", heritageType: "living" })?.property).toBe("living");
  });

  it("점무늬는 불확실성에만 겹친다", () => {
    expect(viewSpecOf(view("uncertainty"))?.dotted).toBe(true);
    for (const kind of ["risk", "type", "environment", "confidence"] as const) {
      expect(viewSpecOf(view(kind))?.dotted).toBe(false);
    }
  });

  it("표시 안 함은 아무 값도 그리지 않는다", () => {
    expect(viewSpecOf(view("none"))).toBeNull();
  });
});

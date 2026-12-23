import { describe, expect, it } from "vitest";
import { boundText, bufferText, factorValueText, looksOutsideRange } from "@/lib/cell-evidence/format";

describe("boundText", () => {
  it.each([
    [50, "m", "50m"],
    [1100, "m", "1,100m"],
    [3, "°", "3°"],
    [25, "°", "25°"],
    [5.75, "°", "5.75°"],
  ])("구간 끝 %f%s는 불필요한 0 없이 %s", (bound, unit, expected) => {
    expect(boundText(bound, unit)).toBe(expected);
  });
});

describe("factorValueText", () => {
  it("평소에는 지형 값과 같은 표기를 쓴다", () => {
    expect(factorValueText(43.9, "m", 50)).toBe("44m");
    expect(factorValueText(1.4, "°", 3)).toBe("1.4°");
    expect(factorValueText(300, "m", null)).toBe("300m");
    expect(factorValueText(14.4, "m", 15)).toBe("14m");
  });

  // 49.6m를 "50m"로 적으면 "50m 미만" 구간과 어긋나 보인다.
  it.each([
    [49.6, 50, "49.6m"],
    [14.5, 15, "14.5m"],
    [1099.6, 1100, "1,099.6m"],
    [399.95, 400, "399.95m"],
  ])("정수로 적으면 위 끝에 닿는 값 %fm(<%fm)는 소수까지 적는다", (value, rangeMax, expected) => {
    expect(factorValueText(value, "m", rangeMax)).toBe(expected);
  });

  it("서버가 이미 구간 끝과 같게 반올림한 값은 고치지 않는다", () => {
    expect(factorValueText(50, "m", 50)).toBe("50m");
    expect(factorValueText(6, "°", 6)).toBe("6.0°");
  });
});

describe("looksOutsideRange", () => {
  it.each([
    [6, 6, true],
    [50, 50, true],
    [49.9, 50, false],
    [50.2, 50, false],
    [50, null, false],
  ])("값 %f, 위 끝 %s → %s", (value, rangeMax, expected) => {
    expect(looksOutsideRange(value, rangeMax)).toBe(expected);
  });
});

describe("bufferText", () => {
  it.each([
    [1000, "1km"],
    [2000, "2km"],
    [5000, "5km"],
    [1500, "1.5km"],
    [500, "500m"],
  ])("%fm는 %s", (meters, expected) => {
    expect(bufferText(meters)).toBe(expected);
  });
});

import { describe, expect, it } from "vitest";
import { formatScale, metersPerPixel, roundToSignificant, scaleDenominator } from "@/lib/scale";

// 기대값은 파이썬으로 따로 계산했다: cos(위도) × 40075016.686 ÷ (512 × 2^줌) ÷ 0.00028
describe("metersPerPixel", () => {
  it("적도 줌 0에서 한 화소는 약 78,271.517m이다", () => {
    expect(metersPerPixel(0, 0)).toBeCloseTo(78271.516965, 4);
  });

  it("줌이 1 오를 때마다 절반이 된다", () => {
    expect(metersPerPixel(35.8562, 11)).toBeCloseTo(metersPerPixel(35.8562, 10) / 2, 9);
  });

  it("경주시 중심 위도에서 줌 10은 약 61.951m이다", () => {
    expect(metersPerPixel(35.8562, 10)).toBeCloseTo(61.951421, 4);
  });

  it("남위와 북위가 같은 값을 준다", () => {
    expect(metersPerPixel(-35.8562, 10)).toBeCloseTo(metersPerPixel(35.8562, 10), 12);
  });

  it("유한하지 않은 입력은 RangeError를 던진다", () => {
    expect(() => metersPerPixel(Number.NaN, 10)).toThrow(RangeError);
    expect(() => metersPerPixel(35, Number.POSITIVE_INFINITY)).toThrow(RangeError);
  });
});

describe("scaleDenominator", () => {
  it("적도 줌 0은 약 2억 7954만이다", () => {
    expect(scaleDenominator(0, 0)).toBeCloseTo(279541132.0173, 1);
  });

  it("경주시 중심 줌 10은 약 221,255이다", () => {
    expect(scaleDenominator(35.8562, 10)).toBeCloseTo(221255.0748, 2);
  });
});

describe("roundToSignificant", () => {
  it.each([
    [221255.0748, 3, 221000],
    [279541132.0173, 3, 280000000],
    [864.2776, 3, 864],
    [874.5811, 3, 875],
    [3457.1105, 3, 3460],
    [1770040.5987, 3, 1770000],
    [0, 3, 0],
  ])("%d를 유효숫자 %d자리로 반올림하면 %d이다", (value, digits, expected) => {
    expect(roundToSignificant(value, digits)).toBe(expected);
  });

  it("유효숫자 자릿수가 1 미만이면 RangeError를 던진다", () => {
    expect(() => roundToSignificant(123, 0)).toThrow(RangeError);
  });
});

describe("formatScale", () => {
  // [위도, 줌, 기대 문자열] — 파이썬으로 계산한 값
  it.each([
    [0, 0, "1:280,000,000"],
    [0, 10, "1:273,000"],
    [35.8562, 7, "1:1,770,000"],
    [35.8562, 9.6, "1:292,000"],
    [35.8562, 10, "1:221,000"],
    [35.8562, 12, "1:55,300"],
    [35.8562, 14, "1:13,800"],
    [35.8562, 16, "1:3,460"],
    [35.8562, 18, "1:864"],
    [36.08, 7, "1:1,770,000"],
    [34.9, 18, "1:875"],
    [60, 10, "1:136,000"],
    [-35.8562, 10, "1:221,000"],
  ])("위도 %d, 줌 %d는 %s이다", (lat, zoom, expected) => {
    expect(formatScale(lat, zoom)).toBe(expected);
  });

  it("사용자 로캘과 상관없이 쉼표로 천 단위를 나눈다", () => {
    expect(formatScale(35.8562, 8)).toBe("1:885,000");
  });
});

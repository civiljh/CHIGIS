import { describe, expect, it } from "vitest";
import {
  formatArea,
  formatCount,
  formatDate,
  formatDateTime,
  formatDistance,
  formatMeasure,
  formatPercent,
  formatScore,
} from "@/lib/format";

const NOT_FINITE = [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY];

describe("formatScore", () => {
  it.each([
    [87.2, "87.2"],
    [100, "100.0"],
    [0, "0.0"],
    [84.9, "84.9"],
    [35, "35.0"],
    [-0, "0.0"],
  ])("%s → %s", (score, text) => {
    expect(formatScore(score)).toBe(text);
  });

  it("서버가 버림한 값 0.0–100.0(0.1 간격)을 바꾸지 않고 그대로 적는다", () => {
    for (let tenths = 0; tenths <= 1000; tenths += 1) {
      const expected = `${Math.floor(tenths / 10)}.${tenths % 10}`;
      expect(formatScore(tenths / 10), String(tenths)).toBe(expected);
    }
  });

  it("다시 반올림하지 않는다(84.96점이 '85.0'으로 보이면 등급과 어긋난다)", () => {
    expect(formatScore(84.96)).toBe("84.9");
  });

  it("계산에서 생긴 부동소수점 오차는 한 단계 내려 적지 않는다", () => {
    expect(formatScore(57.99999999999999)).toBe("58.0");
    expect(formatScore(0.1 + 0.2)).toBe("0.3");
  });
});

describe("formatArea", () => {
  it.each([
    [52340.5, "52,340㎡"],
    [0, "0㎡"],
    [-0, "0㎡"],
    [1, "1㎡"],
    [0.5, "1㎡ 미만"],
    [0.0001, "1㎡ 미만"],
    [999.9, "999㎡"],
    [29_999.96, "29,999㎡"],
    [999_999, "999,999㎡"],
    [999_999.6, "999,999㎡"],
    [1_000_000, "1.00㎢"],
    [1_234_999.9, "1.23㎢"],
    [1_130_000, "1.13㎢"],
    [1.13 * 1_000_000, "1.13㎢"],
    [2_300_000, "2.30㎢"],
    [100_000_000, "100.00㎢"],
    [1_313_580_000, "1,313.58㎢"],
  ])("%s → %s", (area, text) => {
    expect(formatArea(area)).toBe(text);
  });
});

describe("formatDistance", () => {
  it.each([
    [85.4, "85m"],
    [85, "85m"],
    [84.99999999999999, "85m"],
    [85.5, "86m"],
    [0, "0m"],
    [-0, "0m"],
    [-0.4, "0m"],
    [999, "999m"],
    [999.4, "999m"],
    [999.6, "1.0km"],
    [1000, "1.0km"],
    [3400, "3.4km"],
    [3449.9, "3.4km"],
    [3450, "3.5km"],
    [12_345, "12.3km"],
    [1_234_567, "1,234.6km"],
  ])("%s → %s", (distance, text) => {
    expect(formatDistance(distance)).toBe(text);
  });
});

describe("formatPercent, formatCount", () => {
  it.each([
    [31, "31.0%"],
    [12.4, "12.4%"],
    [0, "0.0%"],
    [-0.04, "0.0%"],
    [99.95, "100.0%"],
    [100, "100.0%"],
  ])("백분율 %s → %s", (percent, text) => {
    expect(formatPercent(percent)).toBe(text);
  });

  it.each([
    [0, "0"],
    [999, "999"],
    [131_358, "131,358"],
    [1_000_000, "1,000,000"],
  ])("개수 %s → %s", (count, text) => {
    expect(formatCount(count)).toBe(text);
  });
});

describe("formatDateTime, formatDate (한국 시간)", () => {
  it.each([
    ["2026-12-22T04:27:00Z", "2026. 12. 22. 13:27"],
    ["2026-12-22T13:27:00+09:00", "2026. 12. 22. 13:27"],
    ["2026-12-20T07:03:49Z", "2026. 12. 20. 16:03"],
    ["2026-12-21T15:00:00Z", "2026. 12. 22. 00:00"],
    ["2026-12-31T15:05:00+00:00", "2027. 1. 1. 00:05"],
  ])("일시 %s → %s", (iso, text) => {
    expect(formatDateTime(iso)).toBe(text);
  });

  it.each([
    ["2026-12-20", "2026. 12. 20."],
    ["2026-12-20T18:00:00Z", "2026. 12. 21."],
    ["2027-01-05T00:00:00Z", "2027. 1. 5."],
  ])("날짜 %s → %s", (iso, text) => {
    expect(formatDate(iso)).toBe(text);
  });

  it.each(["", "어제", "2026-13-45"])("읽을 수 없는 값 %j은 예외를 낸다", (iso) => {
    expect(() => formatDateTime(iso)).toThrow(RangeError);
    expect(() => formatDate(iso)).toThrow(RangeError);
  });
});

describe("formatMeasure", () => {
  it.each([
    [43.9, "m", "44m"],
    [44, "m", "44m"],
    [-0.4, "m", "0m"],
    [-12.6, "m", "-13m"],
    [0, "m", "0m"],
    [2000, "m", "2,000m"],
    [3.25, "°", "3.3°"],
    [3, "°", "3.0°"],
    [0, "°", "0.0°"],
    [-0.04, "°", "0.0°"],
    [12.34, "%", "12.3%"],
  ])("%s %s → %s", (value, unit, text) => {
    expect(formatMeasure(value, unit)).toBe(text);
  });

  it("값이 없으면 '자료 없음'이며 0과 구별한다", () => {
    expect(formatMeasure(null, "m")).toBe("자료 없음");
    expect(formatMeasure(null, "°")).toBe("자료 없음");
    expect(formatMeasure(0, "m")).not.toBe("자료 없음");
  });
});

describe("유한하지 않은 값", () => {
  it.each(NOT_FINITE)("%s은 모든 함수에서 예외를 낸다", (value) => {
    expect(() => formatScore(value)).toThrow(RangeError);
    expect(() => formatArea(value)).toThrow(RangeError);
    expect(() => formatDistance(value)).toThrow(RangeError);
    expect(() => formatPercent(value)).toThrow(RangeError);
    expect(() => formatCount(value)).toThrow(RangeError);
    expect(() => formatMeasure(value, "m")).toThrow(RangeError);
  });
});

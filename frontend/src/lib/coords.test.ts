import { describe, expect, it } from "vitest";
import { formatCoordinate, formatLngLat, wrapLongitude } from "@/lib/coords";

describe("formatCoordinate", () => {
  it("소수점 5자리로 표기한다", () => {
    expect(formatCoordinate(129.2247)).toBe("129.22470");
    expect(formatCoordinate(35.856234567)).toBe("35.85623");
  });

  it("5자리 아래를 반올림한다", () => {
    expect(formatCoordinate(129.123456)).toBe("129.12346");
  });

  it("0에 가까운 음수가 -0.00000으로 나오지 않는다", () => {
    expect(formatCoordinate(-0.000001)).toBe("0.00000");
    expect(formatCoordinate(-0)).toBe("0.00000");
  });

  it("음수는 부호를 유지한다", () => {
    expect(formatCoordinate(-12.5)).toBe("-12.50000");
  });

  it("유한하지 않은 값은 RangeError를 던진다", () => {
    expect(() => formatCoordinate(Number.NaN)).toThrow(RangeError);
  });
});

describe("wrapLongitude", () => {
  it("범위 안의 값은 그대로 둔다", () => {
    expect(wrapLongitude(129.2247)).toBeCloseTo(129.2247, 9);
  });

  it("180도를 넘으면 반대편으로 감는다", () => {
    expect(wrapLongitude(489.2247)).toBeCloseTo(129.2247, 9);
    expect(wrapLongitude(-230.7753)).toBeCloseTo(129.2247, 9);
  });
});

describe("formatLngLat", () => {
  it("경도와 위도를 따로 문자열로 돌려준다", () => {
    expect(formatLngLat({ lng: 129.2247, lat: 35.8562 })).toEqual({
      lng: "129.22470",
      lat: "35.85620",
    });
  });

  it("경도를 -180~180으로 정규화한 뒤 표기한다", () => {
    expect(formatLngLat({ lng: 489.2247, lat: 35.8562 }).lng).toBe("129.22470");
  });
});

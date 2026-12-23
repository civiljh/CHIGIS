import { describe, expect, it } from "vitest";
import { analyzedShare } from "@/lib/zone/analyzed-share";

/** 100,000㎡를 그렸을 때. 분석하지 않은 면적은 수면과 시 밖으로 나눈다. */
function zone(analyzed: number, excluded = 100_000 - analyzed, outside = 0) {
  return { area_m2: 100_000, analyzed_area_m2: analyzed, excluded_area_m2: excluded, outside_area_m2: outside };
}

describe("그린 구역 가운데 분석한 비율", () => {
  it.each([
    // 분석한 면적, 비율 문구, 절반이 안 되는지
    [40, "0.1% 미만", true],
    [100, "0.1%", true],
    [400, "0.4%", true],
    [49_960, "49.9%", true],
    [49_999.9, "49.9%", true],
    [50_000, "50.0%", false],
    [57_000, "57.0%", false],
    [99_970, "99.9%", false],
  ])("%s㎡를 분석하면 %s", (analyzed, percent, underHalf) => {
    const share = analyzedShare(zone(analyzed));

    expect(share.percent).toBe(percent);
    expect(share.heading).toBe(underHalf ? "분석한 부분의 결과" : null);
  });

  it("뺀 면적과 밖의 면적이 모두 0이면 100%이고 문장이 없다", () => {
    expect(analyzedShare(zone(100_000, 0, 0))).toEqual({ percent: "100%", sentence: null, heading: null });
  });

  it.each([
    ["수면", zone(100_000, 0.1, 0)],
    ["시 밖", zone(100_000, 0, 0.1)],
  ])("%s 면적이 조금이라도 있으면 100%%라고 하지 않는다(반올림한 분석 면적이 그린 면적과 같아도)", (_, partial) => {
    expect(analyzedShare(partial).percent).toBe("99.9%");
    expect(analyzedShare(partial).sentence).toBe("그린 구역 가운데 99.9%를 분석했습니다.");
  });

  it("비율 문장의 조사가 맞다", () => {
    expect(analyzedShare(zone(49_960)).sentence).toBe("그린 구역 가운데 49.9%를 분석했습니다.");
    expect(analyzedShare(zone(40)).sentence).toBe("그린 구역 가운데 0.1% 미만을 분석했습니다.");
  });

  it("버림이 부동소수점 오차에 흔들리지 않는다", () => {
    // 52,340.5 × 0.57 = 29,834.085
    const share = analyzedShare({
      area_m2: 52_340.5,
      analyzed_area_m2: 29_834.1,
      excluded_area_m2: 22_506.4,
      outside_area_m2: 0,
    });

    expect(share.percent).toBe("57.0%");
  });
});

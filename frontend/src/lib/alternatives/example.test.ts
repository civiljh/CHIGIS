import { afterEach, describe, expect, it } from "vitest";
import { setLanguage } from "@/lib/i18n/language";
import { boundsOf } from "@/lib/zone/geometry";
import { readDocument, writeDocument } from "./document";
import { examplePlan, type ExampleIdKind } from "./example";

const NOW = new Date("2027-01-01T03:00:00.000Z");

/** 종류마다 번호를 매기는 시험용 ID */
function ids() {
  const counts = { plan: 0, alternative: 0, zone: 0 };
  return (kind: ExampleIdKind) => `${kind}-${(counts[kind] += 1)}`;
}

afterEach(() => setLanguage("ko"));

describe("예시 계획", () => {
  it.each([
    [
      "ko",
      "예시 계획(가상)",
      "실제 개발 계획과 관계없는 예시입니다. 구역의 자리와 조건은 지어낸 것입니다.",
      [
        ["두 구역을 함께", ["가상 구역 1", "가상 구역 2"]],
        ["구역 2를 옮긴 안", ["가상 구역 1", "가상 구역 2(옮김)"]],
        ["구역 1만", ["가상 구역 1"]],
      ],
    ],
    [
      "en",
      "Example plan (made-up)",
      "An example that is not a real development plan. The places and conditions of the zones are made up.",
      [
        ["Both zones", ["Made-up zone 1", "Made-up zone 2"]],
        ["Zone 2 moved", ["Made-up zone 1", "Made-up zone 2 (moved)"]],
        ["Zone 1 only", ["Made-up zone 1"]],
      ],
    ],
  ] as const)("%s: 만들 때의 언어로 적고, 저장 형식으로 쓰고 다시 읽으면 같다", (language, name, memo, alternatives) => {
    setLanguage(language);
    const plan = examplePlan(ids(), NOW);
    expect(plan.name).toBe(name);
    expect(plan.memo).toBe(memo);
    expect(plan.alternatives.map((item) => [item.name, item.zones.map((zone) => zone.name)])).toEqual(alternatives);
    // 다른 언어로 바꿔도 만든 이름은 그대로다.
    setLanguage(language === "ko" ? "en" : "ko");
    expect(readDocument(writeDocument(plan))).toEqual({ ok: true, plan });
  });

  it("첫 대안이 기준안이고, 지어낸 자리·크기·조건으로 만들며, 결과는 담지 않는다", () => {
    const plan = examplePlan(ids(), NOW);
    expect([plan.id, plan.createdAt, plan.updatedAt]).toEqual(["plan-1", NOW.toISOString(), NOW.toISOString()]);
    expect(plan.versions).toEqual([]);
    expect(plan.baselineId).toBe(plan.alternatives[0]!.id);
    expect(plan.alternatives.map((item) => [item.id, item.buffer, item.result])).toEqual([
      ["alternative-1", "500", null],
      ["alternative-2", "500", null],
      ["alternative-3", "500", null],
    ]);
    // 구역 번호는 대안마다 새로 둔다.
    const zones = plan.alternatives.flatMap((item) => item.zones);
    expect(new Set(zones.map((zone) => zone.id)).size).toBe(zones.length);
    const form = (building: string, infrastructure: string, depth: string) => ({
      developmentType: "housing",
      buildingArea: building,
      infrastructureArea: infrastructure,
      floorsAbove: "",
      floorsBelow: "",
      excavationDepth: depth,
      buffer: "500",
    });
    const first = form("18000", "9000", "8");
    const second = form("12000", "6000", "6");
    expect(zones.map((zone) => zone.form)).toEqual([first, second, first, second, first]);
    // 중심(경도, 위도)과 크기(m)
    const shapes = zones.map((zone) => {
      const [west, south, east, north] = boundsOf(zone.geometry);
      const lat = (south + north) / 2;
      return [
        Number(((west + east) / 2).toFixed(5)),
        Number(lat.toFixed(5)),
        Math.round((east - west) * 111_320 * Math.cos((lat * Math.PI) / 180)),
        Math.round((north - south) * 111_320),
      ];
    });
    const zone1 = [129.28083, 35.72226, 450, 350];
    const zone2 = [129.2778, 35.7304, 400, 300];
    const moved = [129.271, 35.7267, 400, 300];
    for (const [index, expected] of [zone1, zone2, zone1, moved, zone1].entries()) {
      const [lon, lat, width, height] = shapes[index]!;
      expect([lon, lat]).toEqual(expected.slice(0, 2));
      expect(Math.abs(width! - expected[2]!)).toBeLessThanOrEqual(2);
      expect(Math.abs(height! - expected[3]!)).toBeLessThanOrEqual(2);
    }
  });
});

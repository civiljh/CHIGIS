import { describe, expect, it } from "vitest";
import { appearanceOf, entityFacts, heritageFacts, measureOf, spatialSentence } from "@/lib/graph/describe";
import type { SpatialLink } from "@/lib/graph/neighbors";
import { makeEntity, makeHeritage } from "@/lib/graph/testing";

const link = (overrides: Partial<SpatialLink> = {}): SpatialLink => ({
  same: false,
  overlapArea: null,
  within: false,
  contains: false,
  distance: null,
  ...overrides,
});

describe("사실", () => {
  it("유산은 종류, 지정 종류, 유형, 시대를 적고 시대가 없으면 그렇다고 적는다", () => {
    expect(heritageFacts(makeHeritage(1, { designation: "보물", type: "buddhist", era: "시험 시대" }))).toEqual([
      "유산",
      "보물",
      "불교유산",
      "시험 시대",
    ]);
    // 유형이 없는 자연유산은 유형을 적지 않는다.
    expect(heritageFacts(makeHeritage(1, { designation: "천연 시험", type: null, era: null }))).toEqual([
      "유산",
      "천연 시험",
      "시대 정보 없음",
    ]);
  });

  it("인물은 나라, 신분, 즉위한 해를 적고 모르는 것은 적지 않는다", () => {
    expect(entityFacts(makeEntity("person:가온왕", { dynasty: "시험나라", role: "왕", reign_start: 632 }))).toEqual([
      "인물",
      "시험나라",
      "왕",
      "632년 즉위",
    ]);
    expect(entityFacts(makeEntity("person:가온왕", { reign_start: -57 }))).toEqual(["인물", "기원전 57년 즉위"]);
    expect(entityFacts(makeEntity("person:나래대사", { role: "승려" }))).toEqual(["인물", "승려"]);
  });

  it("절은 경주에 있는지와 곳을, 문헌은 종류를 적는다", () => {
    expect(entityFacts(makeEntity("temple:가온사", { in_gyeongju: true }))).toEqual(["절", "경주에 있는(있던) 절"]);
    expect(entityFacts(makeEntity("temple:먼마을사", { in_gyeongju: false, place: "시험 고을" }))).toEqual([
      "절",
      "경주 밖의 절",
      "시험 고을",
    ]);
    expect(entityFacts(makeEntity("temple:가온사"))).toEqual(["절"]);
    expect(entityFacts(makeEntity("text:기록", { category: "시험 문서" }))).toEqual(["문헌", "시험 문서"]);
  });
});

describe("잰 값", () => {
  it.each<[string, Partial<SpatialLink>, string]>([
    ["겹침과 안", { overlapArea: 3240.7, within: true }, "겹침 3,240㎡ · 안에 있음"],
    ["품음", { overlapArea: 0.5, contains: true }, "겹침 1㎡ 미만 · 품고 있음"],
    ["같은 구역", { same: true, overlapArea: 500 }, "같은 구역 · 겹침 500㎡"],
    ["겹침만", { overlapArea: 12 }, "겹침 12㎡"],
    ["거리", { distance: 120.4 }, "120m"],
    ["맞닿음", { distance: 0 }, "맞닿음"],
    ["반올림하면 0", { distance: 0.4 }, "맞닿음"],
    ["1m", { distance: 0.5 }, "1m"],
  ])("%s", (_name, values, expected) => {
    expect(measureOf(link(values))).toBe(expected);
  });

  it("나온 횟수는 번으로 적고, 이름에만 나오면 그렇다고 적는다", () => {
    expect(appearanceOf(3)).toBe("3번 나옴");
    expect(appearanceOf(0)).toBe("유산 이름에 들어 있음");
  });
});

describe("길의 도형 문장", () => {
  it.each<[string, Partial<SpatialLink>, string]>([
    ["같은 구역", { same: true, overlapArea: 500 }, "두 지정구역이 같습니다."],
    // 안에 있음은 겹침을 함께 뜻하므로 안만 적는다. within: 뒤의 유산이 앞의 유산 안
    ["뒤가 앞의 안", { overlapArea: 9, within: true }, "‘뒤’의 지정구역이 ‘앞’의 지정구역 안에 있습니다."],
    ["앞이 뒤의 안", { overlapArea: 9, contains: true }, "‘앞’의 지정구역이 ‘뒤’의 지정구역 안에 있습니다."],
    ["겹침", { overlapArea: 9 }, "두 구역이 겹칩니다."],
    ["가까움", { distance: 119.6 }, "두 구역이 120m 떨어져 있습니다."],
    ["맞닿음", { distance: 0 }, "두 구역이 맞닿아 있습니다."],
  ])("%s", (_name, values, expected) => {
    expect(spatialSentence(link(values), "앞", "뒤")).toBe(expected);
  });
});

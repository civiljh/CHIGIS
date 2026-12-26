import { describe, expect, it } from "vitest";
import { makeMeta } from "@/test-utils/api-fixtures";
import { referenceSources, shownPlaces, testRows, withTopicParticle } from "./content";
import { makeAddressSummary } from "./testing";

describe("withTopicParticle", () => {
  it.each([
    ["지질, 토양", "지질, 토양은"],
    ["고지형, 지하수", "고지형, 지하수는"],
    ["DEM", "DEM은(는)"],
    ["", "은(는)"],
  ])("%s → %s", (word, expected) => {
    expect(withTopicParticle(word)).toBe(expected);
  });
});

describe("referenceSources", () => {
  it("지정구역과 하천·경계의 자료를 번호로 찾고, 없으면 undefined", () => {
    const zones = { dataset_id: "khs_designated_boundary", title: "지정", attribution: [], retrieved_at: null };
    const base = { dataset_id: "osm_gyeongju", title: "경계", attribution: [], retrieved_at: null };

    expect(referenceSources([base, zones])).toEqual({ zones, base });
    expect(referenceSources(makeMeta().sources)).toEqual({ zones: undefined, base: undefined });
  });
});

describe("주소 요약의 표", () => {
  it("수가 0인 근거는 뺀다", () => {
    expect(shownPlaces(makeAddressSummary()).map((place) => [place.source, place.within_m])).toEqual([
      ["building", 100],
      ["estimate", 150],
      ["estimate", 300],
      ["estimate", 500],
      ["area", null],
    ]);
  });

  it("두 시험의 거리를 모아 가까운 것부터 두고, 없는 시험은 null", () => {
    const rows = testRows(makeAddressSummary());

    expect(rows.map((row) => row.distance)).toEqual([100, 150, 300, 500]);
    expect(rows[0]!.hidden).toBeNull();
    expect(rows[0]!.independent?.count).toBe(60);
    expect(rows[1]!.hidden?.inside_percent).toBe(97);
  });
});

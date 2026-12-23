import { describe, expect, it } from "vitest";
import type { PolygonGeometry, ZoneAnalysis } from "@/lib/api";
import { emptyConditionForm, type ConditionForm } from "@/lib/zone/conditions";
import type { ZoneRecord } from "@/lib/zone/record";
import { buildZoneRequest } from "@/lib/zone/request";
import type { ZoneResult } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE } from "@/lib/zone/testing";
import { makeZoneAnalysis } from "@/test-utils/api-fixtures";
import {
  MAX_COMPARED,
  countAnalyzed,
  defaultSelection,
  listCandidates,
  selectedCandidates,
  toggleSelection,
} from "./candidates";

function zone(id: string, options: { name?: string; geometry?: PolygonGeometry; form?: Partial<ConditionForm> } = {}): ZoneRecord {
  return {
    id,
    name: options.name ?? `구역 ${id}`,
    geometry: options.geometry ?? SQUARE,
    form: { ...emptyConditionForm(), developmentType: "housing", ...options.form },
  };
}

/** 지금 값으로 분석한 결과 */
function resultOf(record: ZoneRecord, overrides: { id?: string; at?: string } = {}): ZoneResult {
  const built = buildZoneRequest(record);
  if (!built.ok) throw new Error("시험용 구역의 조건이 올바르지 않습니다.");
  const base = makeZoneAnalysis();
  const analysis: ZoneAnalysis = {
    ...base,
    analysis: { ...base.analysis, analysis_id: overrides.id ?? base.analysis.analysis_id },
    analyzed_at: overrides.at ?? base.analyzed_at,
  };
  return { request: built.request, analysis };
}

const resultsOf = (...items: [ZoneRecord, Parameters<typeof resultOf>[1]?][]): Record<string, ZoneResult> =>
  Object.fromEntries(items.map(([record, overrides]) => [record.id, resultOf(record, overrides)]));

const states = (zones: readonly ZoneRecord[], results: Record<string, ZoneResult>) =>
  listCandidates(zones, results).map((item) => item.state);

describe("비교할 수 있는 구역", () => {
  it("구역 목록의 순서를 그대로 따르고, 결과가 없는 구역은 아직 분석하지 않은 것이다", () => {
    const zones = [zone("a"), zone("b")];

    const candidates = listCandidates(zones, resultsOf([zones[1]!]));

    expect(candidates.map((item) => item.id)).toEqual(["a", "b"]);
    expect(candidates.map((item) => item.state)).toEqual(["not-analyzed", "ready"]);
    expect(candidates[0]!.input).toBeNull();
  });

  it("보고서와 같은 모양의 자료를 주고, 이름은 지금 이름이다", () => {
    const sent = zone("a", { name: "보낼 때 이름" });
    const renamed = { ...sent, name: "지금 이름" };
    const results = resultsOf([sent]);

    const [candidate] = listCandidates([renamed], results);

    expect(candidate!.state).toBe("ready");
    expect(candidate!.input).toEqual({
      zone: { name: "지금 이름", geometry: SQUARE },
      request: results["a"]!.request,
      analysis: results["a"]!.analysis,
    });
  });

  it.each([
    ["조건", { form: { developmentType: "road" as const } }],
    ["주변 거리", { form: { buffer: "300" } }],
    ["도형", { geometry: OTHER_SQUARE }],
    ["잘못된 입력", { form: { buildingArea: "많이" } }],
  ])("%s을 바꾼 구역의 결과는 오래된 것이다", (_, change) => {
    const before = zone("a");
    const after = zone("a", change);

    expect(states([after], resultsOf([before]))).toEqual(["stale"]);
  });

  it("다른 분석 ID의 결과는 가장 늦게 분석한 것과만 함께 비교한다", () => {
    const zones = [zone("a"), zone("b"), zone("c")];
    // 글자 순서로는 12:00(+09:00)이 05:00(Z)보다 뒤지만, 시각은 05:00Z가 더 늦다.
    const results = resultsOf(
      [zones[0]!, { id: "R1-new", at: "2026-12-26T05:00:00Z" }],
      [zones[1]!, { id: "R1-old", at: "2026-12-26T12:00:00+09:00" }],
      [zones[2]!, { id: "R1-new", at: "2026-12-25T00:00:00Z" }],
    );

    expect(states(zones, results)).toEqual(["ready", "other-analysis", "ready"]);
    expect(listCandidates(zones, results)[1]!.input).toBeNull();
  });

  it("오래된 결과는 가장 늦은 분석을 정할 때 보지 않는다", () => {
    const zones = [zone("a"), zone("b", { form: { developmentType: "road" } })];
    const results = resultsOf(
      [zones[0]!, { id: "R1-old", at: "2026-12-25T00:00:00Z" }],
      [zone("b"), { id: "R1-new", at: "2026-12-26T00:00:00Z" }],
    );

    expect(states(zones, results)).toEqual(["ready", "stale"]);
  });

  it("분석한 구역의 수는 오래되지 않은 결과를 센다(분석 ID가 달라도)", () => {
    const zones = [zone("a"), zone("b"), zone("c", { form: { developmentType: "road" } }), zone("d")];
    const results = resultsOf(
      [zones[0]!, { id: "R1-new", at: "2026-12-26T00:00:00Z" }],
      [zones[1]!, { id: "R1-old", at: "2026-12-25T00:00:00Z" }],
      [zone("c"), undefined],
    );

    expect(states(zones, results)).toEqual(["ready", "other-analysis", "stale", "not-analyzed"]);
    expect(countAnalyzed(listCandidates(zones, results))).toBe(2);
  });
});

describe("이름이 같은 구역", () => {
  it("목록 순서를 붙여 구별하고, 다른 이름은 그대로 둔다", () => {
    const zones = [zone("a", { name: "창고 부지" }), zone("b", { name: "공장" }), zone("c", { name: "창고 부지" })];

    const candidates = listCandidates(zones, resultsOf([zones[0]!], [zones[2]!]));

    expect(candidates.map((item) => item.label)).toEqual(["창고 부지 (목록 1번째)", "공장", "창고 부지 (목록 3번째)"]);
    expect(candidates[2]!.input!.zone.name).toBe("창고 부지 (목록 3번째)");
  });

  it("화면에 같아 보이는 이름(공백 수, 조합형 글자)도 구별한다", () => {
    const zones = [
      zone("a", { name: "창고  부지" }),
      zone("b", { name: "창고 부지 " }),
      zone("c", { name: "창고 부지".normalize("NFD") }),
      zone("d", { name: "창고부지" }),
    ];

    const labels = listCandidates(zones, {}).map((item) => item.label);

    expect(labels.slice(0, 3)).toEqual([
      "창고  부지 (목록 1번째)",
      "창고 부지  (목록 2번째)",
      `${"창고 부지".normalize("NFD")} (목록 3번째)`,
    ]);
    expect(labels[3]).toBe("창고부지");
  });
});

describe("고르기", () => {
  const five = ["a", "b", "c", "d", "e"].map((id) => zone(id));
  // c는 분석하지 않았다.
  const results = resultsOf([five[0]!], [five[1]!], [five[3]!], [five[4]!]);
  const candidates = listCandidates(five, results);
  const ids = (chosen: readonly string[]) => selectedCandidates(candidates, chosen).map((item) => item.id);

  it("처음에는 목록 순서로 고를 수 있는 앞의 구역 셋을 고른다", () => {
    expect(MAX_COMPARED).toBe(3);
    expect(defaultSelection(candidates)).toEqual(["a", "b", "d"]);
  });

  it("고를 수 있는 것이 하나뿐이면 하나만 고른다", () => {
    const zones = [zone("a"), zone("b")];

    expect(defaultSelection(listCandidates(zones, resultsOf([zones[1]!])))).toEqual(["b"]);
  });

  it("셋을 고르면 더 고를 수 없고, 하나를 빼면 다시 고를 수 있다", () => {
    const three = defaultSelection(candidates);

    expect(toggleSelection(candidates, three, "e")).toEqual(["a", "b", "d"]);
    const two = toggleSelection(candidates, three, "b");
    expect(two).toEqual(["a", "d"]);
    expect(toggleSelection(candidates, two, "e")).toEqual(["a", "d", "e"]);
  });

  it("고른 순서와 관계없이 목록의 순서로 돌려준다", () => {
    expect(toggleSelection(candidates, ["e", "d"], "a")).toEqual(["a", "d", "e"]);
    expect(ids(["e", "a"])).toEqual(["a", "e"]);
  });

  it("고를 수 없는 구역은 고르지 않는다", () => {
    expect(toggleSelection(candidates, ["a"], "c")).toEqual(["a"]);
    expect(toggleSelection(candidates, ["a"], "없는 구역")).toEqual(["a"]);
    expect(ids(["a", "c", "없는 구역"])).toEqual(["a"]);
  });

  it("고른 뒤에 고를 수 없게 된 구역은 빠지고, 셋을 넘지 않는다", () => {
    const changed = [five[0]!, zone("b", { form: { developmentType: "road" } }), ...five.slice(2)];
    const after = listCandidates(changed, results);

    expect(selectedCandidates(after, ["a", "b", "d"]).map((item) => item.id)).toEqual(["a", "d"]);
    expect(ids(["a", "b", "d", "e"])).toEqual(["a", "b", "d"]);
  });
});

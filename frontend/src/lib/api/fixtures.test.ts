import { describe, expect, it } from "vitest";
import { analyzeZone, getCell, getMeta, type ClassShare, type ZonePart } from "@/lib/api";
import { classOf } from "@/lib/metrics";
import { makeCell, makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { jsonResponse } from "@/test-utils/fetch";

const answer = (body: unknown) => async () => jsonResponse(body);
const sum = (values: readonly number[]) => values.reduce((total, value) => total + value, 0);
const areaOf = (shares: readonly ClassShare[]) => sum(shares.map((share) => share.area_m2));

describe("시험용 자료", () => {
  it("형식 확인을 통과한다", async () => {
    await expect(getMeta({ fetchFn: answer(makeMeta()) })).resolves.toBeTruthy();
    await expect(getCell("x", { fetchFn: answer(makeCell()) })).resolves.toBeTruthy();
    const request = { name: "시험 구역", geometry: makeCell().polygon, conditions: { development_type: "other" as const } };
    await expect(analyzeZone(request, { fetchFn: answer(makeZoneAnalysis()) })).resolves.toBeTruthy();
  });

  it("시뮬레이션 자료이며 유산 이름은 시험용이다", () => {
    for (const analysis of [makeMeta().analysis, makeCell().analysis, makeZoneAnalysis().analysis]) {
      expect(analysis.data_status).toBe("simulated");
    }
    const { heritage: cell } = makeCell();
    const { heritage: zone } = makeZoneAnalysis();
    const names = [...cell.overlaps, cell.nearest, ...zone.overlaps, ...zone.nearby, zone.nearest].map((item) => item?.name);
    expect(names.length).toBeGreaterThan(3);
    for (const name of names) expect(name).toMatch(/^시험용 유산 \d+$/);
  });

  it("유형 네 개의 요소 구성이 다르다(세 요소, 두 요소, 표본이 적어 근접도만)", () => {
    const meta = makeMeta();
    const cell = makeCell();
    const composition = Object.fromEntries(cell.types.map((type) => [type.key, type.components.map((c) => c.key)]));

    expect(composition).toEqual({
      living: ["environment", "proximity", "rule"],
      buddhist: ["environment", "proximity"],
      tomb: ["environment", "proximity"],
      fortress: ["proximity"],
    });
    for (const type of meta.heritage_types) expect(type.components).toEqual(composition[type.key]);
    expect(cell.types.filter((type) => type.small_sample).map((type) => type.key)).toEqual(["fortress"]);
  });

  it("등급과 점수가 맞고, 유형은 점수가 높은 순서이며 첫째가 우세 유형이다", () => {
    const meta = makeMeta();
    const [risk, confidence, uncertainty] = meta.metrics;
    const cell = makeCell();

    for (const [value, metric] of [
      [cell.risk, risk],
      [cell.environment, risk],
      [cell.confidence, confidence],
      [cell.uncertainty, uncertainty],
      ...cell.types.map((type) => [type, risk] as const),
    ] as const) {
      const expected = classOf(value.score, metric?.classes ?? []);
      expect([value.level, value.label]).toEqual([expected.level, expected.label]);
    }
    const scores = cell.types.map((type) => type.score);
    expect(scores).toEqual([...scores].sort((a, b) => b - a));
    expect(cell.risk.dominant_type).toBe(cell.types[0]?.key);
  });

  it("감점의 합은 100 − 신뢰도다", () => {
    const { confidence } = makeCell();

    expect(sum(confidence.deductions.map((item) => item.points))).toBeCloseTo(100 - confidence.score, 10);
  });

  it("등급별 면적의 합은 전체 면적과 같고 비율의 합은 100이다", () => {
    const zone = makeZoneAnalysis();
    const parts: ZonePart[] = [zone.inside, zone.surroundings as ZonePart];
    for (const part of parts) {
      const groups = [part.risk, part.environment, ...part.types, part.confidence, part.uncertainty];
      for (const group of groups) {
        expect(areaOf(group.classes)).toBe(part.area_m2);
        // 0.1 단위 정수로 더하면 부동소수 오차 없이 합이 정확히 100.0인지 볼 수 있다.
        for (const { percent } of group.classes) expect(percent).toBe(Math.round(percent * 10) / 10);
        expect(sum(group.classes.map((share) => Math.round(share.percent * 10)))).toBe(1000);
      }
    }
    expect(zone.inside.area_m2).toBe(zone.zone.analyzed_area_m2);
    expect(zone.zone.analyzed_area_m2 + zone.zone.excluded_area_m2 + zone.zone.outside_area_m2).toBeCloseTo(zone.zone.area_m2, 6);
  });

  it("'높음' 이상 면적과 굴착 겹침 범위가 등급별 면적과 맞는다", () => {
    const zone = makeZoneAnalysis();
    const high = areaOf(zone.inside.risk.classes.filter((share) => share.level >= 4));
    const { impact } = zone;

    expect(impact.high_risk_area_m2).toBe(high);
    expect(impact.excavation_in_high_risk_m2).toEqual({
      min: Math.max(0, impact.excavation_area_m2 + high - zone.inside.area_m2),
      max: Math.min(impact.excavation_area_m2, high),
    });
  });

  it("부를 때마다 새 객체를 만든다", () => {
    const first = makeCell();
    (first.types[0]?.components[0] as { score: number }).score = 0;
    (first.confidence.deductions[0] as { points: number }).points = 99;
    const changed = makeZoneAnalysis();
    (changed.inside.risk.classes[0] as { area_m2: number }).area_m2 = 1;
    const meta = makeMeta();
    (meta.metrics[0]?.classes[0] as { max: number }).max = 1;

    expect(makeCell().types[0]?.components[0]?.score).toBe(78.1);
    expect(makeCell().confidence.deductions[0]?.points).toBe(15);
    expect(makeZoneAnalysis().inside.risk.classes[0]?.area_m2).toBe(0);
    expect(makeMeta().metrics[0]?.classes[0]?.max).toBe(35);
  });

  it("overrides는 맨 위 항목을 통째로 바꾼다", () => {
    const warnings = [{ code: "far_from_known_sites", message: "시험용 경고" }];

    expect(makeCell({ warnings }).warnings).toEqual(warnings);
    expect(makeMeta({ validation: null }).validation).toBeNull();
    expect(makeZoneAnalysis({ warnings: [] }).warnings).toEqual([]);
  });
});

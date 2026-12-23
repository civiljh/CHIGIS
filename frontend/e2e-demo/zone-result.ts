/**
 * "개발 구역" 패널의 분석 결과가 같은 요청의 `POST /api/v1/zones/analyze` 응답과 같은지 확인한다.
 * 숫자 칸은 글자 전체를 맞춰 본다(일부만 맞으면 "2.5%"가 "52.5%"에도 들어맞는다).
 */
import { expect, type Locator, type Page } from "@playwright/test";
import type { ClassShare, HeritageRef, Meta, TypeSummary, ZoneAnalysis } from "../src/lib/api";
import {
  CHECK_STATUS_TEXT,
  STATUS_TEXT,
  ZONE_TEXT,
  areaText,
  dateText,
  dateTimeText,
  distanceText,
  percentText,
  scoreText,
  volumeText,
} from "./format";

export const zonePanel = (page: Page): Locator => page.getByRole("complementary", { name: "개발 구역" });
export const selectedZone = (page: Page): Locator => zonePanel(page).getByRole("group", { name: "선택한 구역" });
export const zoneResult = (page: Page): Locator => zonePanel(page).getByRole("region", { name: "분석 결과", exact: true });

export const STALE_TEXT = "구역이나 조건이 바뀌었습니다. 다시 분석하세요.";

/** 결과 안에서 제목(h3)이 정확히 그 말인 묶음 */
const section = (result: Locator, heading: string): Locator =>
  result.locator(`xpath=.//section[h3[normalize-space(.)="${heading}"]]`);

/** 항목 이름(dt)이 정확히 그 말인 줄의 값 */
export const value = (scope: Locator, term: string): Locator =>
  scope.locator(`xpath=.//dl/div[dt[normalize-space(.)="${term}"]]/dd`);

/** 그 표에서 첫 칸이 정확히 그 말인 줄의 나머지 칸 */
export const cells = (scope: Locator, caption: string, title: string): Locator =>
  scope
    .getByRole("table", { name: caption, exact: true })
    .locator(`xpath=./tbody/tr[th[normalize-space(.)="${title}"]]/td`);

/** 등급별 비율 막대 아래의 글자 목록: 다섯 등급의 이름과 비율 */
export async function expectBar(scope: Locator, label: string, shares: readonly ClassShare[]): Promise<void> {
  expect(shares).toHaveLength(5);
  await expect(scope.getByRole("list", { name: label, exact: true }).getByRole("listitem")).toHaveText(
    shares.map((share) => `${share.label} ${percentText(share.percent)}`),
  );
}

async function expectSummary(result: Locator, analysis: ZoneAnalysis): Promise<void> {
  const { recommendation, warnings, zone } = analysis;
  // 시연 구역은 모두 육지 안이라 "일부만 분석" 문장이 나오지 않는다.
  expect([zone.excluded_area_m2, zone.outside_area_m2]).toEqual([0, 0]);
  const summary = result.getByRole("region", { name: "조사 우선순위 의견", exact: true });
  const shown = (text: string) => expect(summary.getByText(text, { exact: true })).toBeVisible();
  await shown(recommendation.text);
  for (const note of recommendation.notes) await shown(note);
  await shown("참고 의견이며 법적 판단이 아닙니다.");
  if (analysis.analysis.data_status !== "real") await shown(STATUS_TEXT[analysis.analysis.data_status]);
  for (const warning of warnings) await expect(result.getByText(warning.message, { exact: true })).toBeVisible();
}

async function expectMetrics(result: Locator, analysis: ZoneAnalysis): Promise<void> {
  const { zone, inside } = analysis;
  const shape = section(result, "구역");
  await expect(value(shape, "면적")).toHaveText(areaText(zone.area_m2));
  await expect(value(shape, "둘레")).toHaveText(distanceText(zone.perimeter_m));
  await expect(value(shape, "분석한 면적")).toHaveText(areaText(zone.analyzed_area_m2));
  await expect(value(shape, "수면(분석 안 함)")).toHaveText("없음");
  await expect(value(shape, "경주시 밖")).toHaveText("없음");

  const risk = section(result, "위험도");
  await expectBar(risk, "구역 안 위험도 등급별 면적", inside.risk.classes);
  const table = risk.getByRole("table", { name: "위험도 등급별 면적(구역 안)", exact: true });
  await expect(table.locator("tbody tr")).toHaveCount(5);
  expect(inside.risk.classes).toHaveLength(5);
  for (const share of inside.risk.classes) {
    await expect(cells(risk, "위험도 등급별 면적(구역 안)", share.label)).toHaveText([
      areaText(share.area_m2),
      percentText(share.percent),
    ]);
  }
  await expect(value(risk, "평균")).toHaveText(scoreText(inside.risk.mean));
  await expect(value(risk, "최고")).toHaveText(scoreText(inside.risk.max));
  await expect(
    risk.getByText(
      `환경 유사도(지형 조건만) 평균 ${scoreText(inside.environment.mean)} · 최고 ${scoreText(inside.environment.max)}`,
      { exact: true },
    ),
  ).toBeVisible();

  const confidence = section(result, "데이터 신뢰도");
  await expectBar(confidence, "구역 안 신뢰도 등급별 면적", inside.confidence.classes);
  await expect(value(confidence, "평균")).toHaveText(scoreText(inside.confidence.mean));
  await expect(value(confidence, "가장 낮은 값")).toHaveText(scoreText(inside.confidence.min));
  const uncertainty = section(result, "예측 불확실성");
  await expectBar(uncertainty, "구역 안 불확실성 등급별 면적", inside.uncertainty.classes);
  await expect(value(uncertainty, "평균")).toHaveText(scoreText(inside.uncertainty.mean));
  await expect(value(uncertainty, "가장 높은 값")).toHaveText(scoreText(inside.uncertainty.max));
}

async function expectSurroundings(result: Locator, analysis: ZoneAnalysis): Promise<void> {
  const { inside, surroundings } = analysis;
  const distance = distanceText(surroundings.buffer_m);
  const heading = `주변 ${distance}와 비교`;
  const around = section(result, heading);
  const { risk, environment, confidence, uncertainty } = surroundings;
  if (!risk || !environment || !confidence || !uncertainty) throw new Error("주변에 분석할 육지가 없습니다.");

  await expect(value(around, "주변에서 분석한 면적")).toHaveText(areaText(surroundings.area_m2));
  for (const [name, mine, theirs] of [
    ["위험도", inside.risk, risk],
    ["신뢰도", inside.confidence, confidence],
    ["불확실성", inside.uncertainty, uncertainty],
  ] as const) {
    await expectBar(around, `구역 안 ${name}`, mine.classes);
    await expectBar(around, `주변 ${distance} ${name}`, theirs.classes);
  }
  const rows: readonly (readonly [string, number, number])[] = [
    ["위험도 평균", inside.risk.mean, risk.mean],
    ["위험도 최고", inside.risk.max, risk.max],
    ["환경 유사도 평균", inside.environment.mean, environment.mean],
    ["신뢰도 평균", inside.confidence.mean, confidence.mean],
    ["신뢰도 가장 낮은 값", inside.confidence.min, confidence.min],
    ["불확실성 평균", inside.uncertainty.mean, uncertainty.mean],
    ["불확실성 가장 높은 값", inside.uncertainty.max, uncertainty.max],
  ];
  for (const [title, mine, theirs] of rows) {
    await expect(cells(around, heading, title)).toHaveText([scoreText(mine), scoreText(theirs)]);
  }
}

async function expectTypeRows(result: Locator, types: readonly TypeSummary[]): Promise<void> {
  const scope = section(result, "유형별 결과");
  const table = scope.getByRole("table", { name: "유형별 위험도(구역 안)", exact: true });
  await expect(table.locator("tbody tr")).toHaveCount(types.length);
  for (const type of types) {
    await expect(cells(scope, "유형별 위험도(구역 안)", type.name)).toHaveText([scoreText(type.mean), scoreText(type.max)]);
  }
}

/** 지정유산 한 줄: 이름, "종목 · 구역 종류 · 유형 · 시대", 그 밖의 한 줄 */
export function heritageLines(item: HeritageRef, types: readonly TypeSummary[], last: string): string[] {
  const facts = [
    item.designation,
    ZONE_TEXT[item.zone],
    types.find((type) => type.key === item.type)?.name,
    item.era ?? "시대 자료 없음",
  ];
  return [item.name, facts.filter(Boolean).join(" · "), last];
}

export const awayText = (meters: number): string => (meters === 0 ? "구역과 겹칩니다" : distanceText(meters));

/** 작은 제목(h4) 바로 다음의 목록이나 문장 */
const after = (scope: Locator, heading: string): Locator =>
  scope.locator(`xpath=.//h4[normalize-space(.)="${heading}"]/following-sibling::*[1]`);

export async function expectItems(list: Locator, expected: readonly string[][]): Promise<void> {
  const items = list.locator("xpath=./li");
  await expect(items).toHaveCount(expected.length);
  for (const [index, lines] of expected.entries()) {
    await expect(items.nth(index).locator("p")).toHaveText(lines);
  }
}

async function expectHeritage(result: Locator, analysis: ZoneAnalysis): Promise<void> {
  const { overlaps, nearby, nearest } = analysis.heritage;
  const { types } = analysis.inside;
  const distance = distanceText(analysis.surroundings.buffer_m);
  const scope = section(result, "지정유산");

  const overlapList = after(scope, "겹치는 지정·보호구역");
  if (overlaps.length === 0) await expect(overlapList).toHaveText("겹치는 지정·보호구역이 없습니다.");
  else {
    await expectItems(
      overlapList,
      overlaps.map((item) => heritageLines(item, types, `겹친 면적 ${areaText(item.overlap_area_m2)}`)),
    );
  }

  const nearbyList = after(scope, `주변 ${distance} 안`);
  if (nearby.length === 0) await expect(nearbyList).toHaveText(`주변 ${distance} 안에 더 있는 지정·보호구역이 없습니다.`);
  else {
    const byDistance = [...nearby].sort((a, b) => a.distance_m - b.distance_m);
    await expectItems(nearbyList, byDistance.map((item) => heritageLines(item, types, awayText(item.distance_m))));
  }

  if (!nearest) throw new Error("가장 가까운 지정유산이 없습니다.");
  await expectItems(after(scope, "가장 가까운 것"), [heritageLines(nearest, types, awayText(nearest.distance_m))]);
}

async function expectImpact(result: Locator, analysis: ZoneAnalysis): Promise<void> {
  const { impact } = analysis;
  const scope = section(result, "개발 조건에 따른 영향");
  const { min, max } = impact.excavation_in_high_risk_m2;
  // 시연의 구역은 모두 "높음" 이상 구간과 굴착 깊이가 있다.
  expect(impact.high_risk_area_m2).toBeGreaterThan(0);
  expect(impact.excavation_volume_m3).not.toBeNull();
  await expect(value(scope, "개발 유형")).toHaveText("주택");
  await expect(value(scope, "굴착 예상 면적")).toHaveText(areaText(impact.excavation_area_m2));
  await expect(value(scope, "굴착 예상 부피")).toHaveText(volumeText(impact.excavation_volume_m3 ?? Number.NaN));
  await expect(value(scope, "‘높음’ 이상 구간")).toHaveText(areaText(impact.high_risk_area_m2));
  await expect(value(scope, "겹쳐 굴착될 수 있는 범위")).toHaveText(
    min === max ? areaText(max) : `${areaText(min)}–${areaText(max)}`,
  );
  const sentence = impact.avoidable_by_layout
    ? "배치를 조정하면 ‘높음’ 이상 구간을 피할 수 있습니다(면적만 비교)."
    : "‘높음’ 이상 구간을 모두 피하기는 어렵습니다(면적만 비교).";
  await expect(scope.getByText(sentence, { exact: true })).toBeVisible();
}

async function expectChecks(result: Locator, analysis: ZoneAnalysis): Promise<void> {
  const scope = section(result, "확인할 사항");
  const items = scope.locator("xpath=./ul/li");
  expect(analysis.checks).toHaveLength(4);
  await expect(items).toHaveCount(4);
  for (const [index, check] of analysis.checks.entries()) {
    const item = items.nth(index);
    await expect(item.locator("p")).toHaveText([`${CHECK_STATUS_TEXT[check.status]} ${check.title}`, check.detail]);
    const links = item.getByRole("link");
    await expect(links).toHaveText(check.laws.map((law) => law.title));
    for (const [at, law] of check.laws.entries()) await expect(links.nth(at)).toHaveAttribute("href", law.url);
  }
  await expect(scope.getByText(`법령 확인일 ${dateText(analysis.law_checked_on)}`, { exact: true })).toBeVisible();
}

async function expectLimits(result: Locator, analysis: ZoneAnalysis, meta: Meta): Promise<void> {
  const scope = section(result, "한계와 출처");
  await expect(scope.locator("xpath=./ul[1]/li")).toHaveText([...analysis.limitations]);
  for (const id of analysis.source_ids) {
    const source = meta.sources.find((item) => item.dataset_id === id);
    if (!source) throw new Error(`분석 정보에 없는 자료입니다: ${id}`);
    const item = scope.locator("li").filter({ has: result.page().getByText(source.title, { exact: true }) });
    for (const line of source.attribution) await expect(item).toContainText(line);
    if (source.retrieved_at) await expect(item).toContainText(`수집 ${dateText(source.retrieved_at)}`);
  }
  await expect(value(scope, "분석 자료 상태")).toHaveText(STATUS_TEXT[analysis.analysis.data_status]);
  await expect(value(scope, "분석 ID")).toHaveText(analysis.analysis.analysis_id);
  await expect(value(scope, "분석 시각")).toHaveText(dateTimeText(analysis.analyzed_at));
}

/** 세 지표를 합친 값을 만들지 않는다: 항목 이름과 제목에 "종합·합산" 같은 말이 없다(한계 문장은 보지 않는다). */
async function expectNoCombinedScore(result: Locator): Promise<void> {
  const labels = await result.locator("dt, th, h3, h4, caption").allTextContents();
  expect(labels.length).toBeGreaterThan(10);
  expect(labels.filter((label) => /종합|합산|합친|통합|총점/.test(label))).toEqual([]);
}

/** 선택한 구역의 크기 줄과 "분석 결과"의 모든 수치 */
export async function expectZoneResult(page: Page, analysis: ZoneAnalysis, meta: Meta): Promise<void> {
  const { zone } = analysis;
  const chosen = selectedZone(page);
  await expect(chosen.getByText(`면적 ${areaText(zone.area_m2)}`, { exact: true })).toBeVisible();
  await expect(chosen.getByText(`둘레 ${distanceText(zone.perimeter_m)}`, { exact: true })).toBeVisible();
  await expect(chosen.getByText("분석 결과", { exact: true })).toBeVisible();

  const result = zoneResult(page);
  await expect(result.locator("[data-stale]")).toHaveAttribute("data-stale", "false");
  await expect(result.getByText(STALE_TEXT, { exact: true })).toHaveCount(0);
  await expectSummary(result, analysis);
  await expectMetrics(result, analysis);
  await expectSurroundings(result, analysis);
  await expectTypeRows(result, analysis.inside.types);
  await expectHeritage(result, analysis);
  await expectImpact(result, analysis);
  await expectChecks(result, analysis);
  await expectLimits(result, analysis, meta);
  await expectNoCombinedScore(result);
}

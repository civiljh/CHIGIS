/**
 * 시연 8: 분석한 구역의 "보고서 보기"로 새 탭의 보고서를 열고, 필수 항목이 그 분석 응답과 같은지,
 * 지도 그림이 실제로 들어 있는지, A4 두 쪽 이상의 PDF가 되는지 본다. 보고서의 값과 문장은 화면 코드를
 * 가져다 쓰지 않고 응답에서 여기서 만들어 맞춰 본다.
 */
import { expect, type Locator, type Page } from "@playwright/test";
import { decodePng, hexToRgb, isClose } from "../e2e/png";
import type { Meta, ZoneAnalysis } from "../src/lib/api";
import {
  CHECK_STATUS_TEXT,
  STATUS_TEXT,
  areaText,
  coordinateText,
  dateStampText,
  dateText,
  dateTimeText,
  distanceText,
  intervalText,
  percentText,
  scoreText,
  volumeText,
} from "./format";
import { captured } from "./steps";
import { awayText, cells, expectBar, expectItems, heritageLines, value, zoneResult } from "./zone-result";
import { ZONE_NAME, type Analyzed } from "./zone-steps";

const DOCUMENT_NAME = "문화유산 사전 검토 보고서(초안)";
/** 작성자 의견으로 적어 보는 가상의 문장 */
const NOTE = "시연용 가상 의견: 설계를 확정하기 전에 현장 확인을 먼저 검토";
/** 지도 그림의 선택한 구역 선 색 */
const ZONE_LINE_COLOR = "#0a6652";

export interface ReportOptions {
  origin: string;
  /** "blocked"면 배경지도를 받지 못했다는 안내가 있어야 한다. */
  basemap: "online" | "blocked";
  /** 저장할 PDF의 경로 */
  pdfPath: string;
}

const region = (report: Page, heading: string): Locator => report.getByRole("region", { name: heading, exact: true });

/** 작은 제목(h3) 바로 다음의 목록이나 문장 */
const following = (scope: Locator, heading: string): Locator =>
  scope.locator(`xpath=.//h3[normalize-space(.)="${heading}"]/following-sibling::*[1]`);

/** "보고서 보기"를 눌러 열린 새 탭. 지도 그림까지 정해져 인쇄 단추가 켜질 때까지 기다린다. */
async function openReport(page: Page): Promise<Page> {
  const [report] = await Promise.all([
    page.context().waitForEvent("page"),
    zoneResult(page).getByRole("link", { name: "보고서 보기", exact: true }).click(),
  ]);
  // 고른 언어를 이 브라우저가 기억하므로 새 탭의 보고서도 한국어다.
  await expect(report.locator("html")).toHaveAttribute("lang", "ko");
  await expect(report.getByRole("heading", { level: 1, name: DOCUMENT_NAME, exact: true })).toBeVisible();
  // 화면은 지도 그림을 최대 20초 기다린 뒤 인쇄를 연다.
  await expect(report.getByRole("button", { name: "인쇄 또는 PDF로 저장", exact: true })).toBeEnabled({ timeout: 40_000 });
  return report;
}

/** 주소에는 무작위 8자만, 제목에는 문서 이름과 날짜만 있다. 만든 시각을 돌려준다. */
async function expectAddressAndTitle(report: Page, analysis: ZoneAnalysis, origin: string): Promise<string> {
  const url = report.url();
  const id = new URL(url).hash.slice(1);
  expect(id).toMatch(/^[a-z2-7]{8}$/);
  expect(url).toBe(`${origin}/report/#${id}`);
  const stored = await report.evaluate((key) => window.localStorage.getItem(key), `chigis.report.v1.${id}`);
  if (stored === null) throw new Error("보고서 자료가 브라우저에 저장되어 있지 않습니다.");
  const { createdAt, input } = JSON.parse(stored) as { createdAt: string; input: { analysis: ZoneAnalysis } };
  // 방금 다시 분석한 결과로 만든 보고서다(분석 시각은 초 단위라 면적도 본다).
  expect(input.analysis.zone.area_m2).toBe(analysis.zone.area_m2);
  expect(input.analysis.analyzed_at).toBe(analysis.analyzed_at);
  expect(Math.abs(Date.now() - Date.parse(createdAt))).toBeLessThan(120_000);
  await expect(report).toHaveTitle(`${DOCUMENT_NAME} ${dateStampText(createdAt)}`);
  return createdAt;
}

async function expectTarget(report: Page, { zone }: ZoneAnalysis): Promise<void> {
  // 시연 구역은 모두 육지 안이라 전부 분석한다.
  expect([zone.excluded_area_m2, zone.outside_area_m2]).toEqual([0, 0]);
  const scope = region(report, "대상 구역");
  for (const [term, text] of [
    ["이름", ZONE_NAME],
    ["중심 좌표", `경도 ${coordinateText(zone.center.lon)}, 위도 ${coordinateText(zone.center.lat)}`],
    ["면적", areaText(zone.area_m2)],
    ["둘레", distanceText(zone.perimeter_m)],
    ["분석한 면적", areaText(zone.analyzed_area_m2)],
    ["분석한 비율", "100%"],
    ["수면(분석 안 함)", "없음"],
    ["경주시 밖", "없음"],
  ] as const) {
    await expect(value(scope, term)).toHaveText(text);
  }
}

/** 조사 권고(의견과 이유)와 주의할 점 */
async function expectOpinion(report: Page, { recommendation, warnings }: ZoneAnalysis): Promise<void> {
  const scope = region(report, "조사 우선순위 의견");
  for (const text of [recommendation.text, ...recommendation.notes, "참고 의견이며 법적 판단이 아닙니다."]) {
    await expect(scope.getByText(text, { exact: true })).toBeVisible();
  }
  const noted = region(report, "주의할 점");
  if (warnings.length === 0) await expect(noted).toContainText("따로 알린 주의할 점이 없습니다.");
  for (const warning of warnings) await expect(noted.getByText(warning.message, { exact: true })).toBeVisible();
}

/** 위험도, 데이터 신뢰도, 예측 불확실성을 따로 적는다. */
async function expectMetrics(report: Page, { inside }: ZoneAnalysis): Promise<void> {
  const risk = region(report, "위험도");
  await expectBar(risk, "구역 안 위험도 등급별 면적", inside.risk.classes);
  const caption = "위험도 등급별 면적(구역 안)";
  await expect(risk.getByRole("table", { name: caption, exact: true }).locator("tbody tr")).toHaveCount(5);
  for (const share of inside.risk.classes) {
    await expect(cells(risk, caption, share.label)).toHaveText([areaText(share.area_m2), percentText(share.percent)]);
  }
  await expect(value(risk, "평균")).toHaveText(scoreText(inside.risk.mean));
  await expect(value(risk, "최고")).toHaveText(scoreText(inside.risk.max));
  const environment = `환경 유사도(지형 조건만) 평균 ${scoreText(inside.environment.mean)} · 최고 ${scoreText(inside.environment.max)}`;
  await expect(risk.getByText(environment, { exact: true })).toBeVisible();

  const confidence = region(report, "데이터 신뢰도");
  await expectBar(confidence, "구역 안 신뢰도 등급별 면적", inside.confidence.classes);
  await expect(value(confidence, "평균")).toHaveText(scoreText(inside.confidence.mean));
  await expect(value(confidence, "가장 낮은 값")).toHaveText(scoreText(inside.confidence.min));

  const uncertainty = region(report, "예측 불확실성");
  await expectBar(uncertainty, "구역 안 불확실성 등급별 면적", inside.uncertainty.classes);
  await expect(value(uncertainty, "평균")).toHaveText(scoreText(inside.uncertainty.mean));
  await expect(value(uncertainty, "가장 높은 값")).toHaveText(scoreText(inside.uncertainty.max));
}

async function expectSurroundings(report: Page, { inside, surroundings }: ZoneAnalysis): Promise<void> {
  const distance = distanceText(surroundings.buffer_m);
  const heading = `주변 ${distance}와 비교`;
  const scope = region(report, heading);
  const { risk, environment, confidence, uncertainty } = surroundings;
  if (!risk || !environment || !confidence || !uncertainty) throw new Error("주변에 분석할 육지가 없습니다.");
  await expect(value(scope, "주변에서 분석한 면적")).toHaveText(areaText(surroundings.area_m2));
  for (const [name, mine, theirs] of [
    ["위험도", inside.risk, risk],
    ["신뢰도", inside.confidence, confidence],
    ["불확실성", inside.uncertainty, uncertainty],
  ] as const) {
    await expectBar(scope, `구역 안 ${name}`, mine.classes);
    await expectBar(scope, `주변 ${distance} ${name}`, theirs.classes);
  }
  for (const [title, mine, theirs] of [
    ["위험도 평균", inside.risk.mean, risk.mean],
    ["위험도 최고", inside.risk.max, risk.max],
    ["환경 유사도 평균", inside.environment.mean, environment.mean],
    ["신뢰도 평균", inside.confidence.mean, confidence.mean],
    ["신뢰도 가장 낮은 값", inside.confidence.min, confidence.min],
    ["불확실성 평균", inside.uncertainty.mean, uncertainty.mean],
    ["불확실성 가장 높은 값", inside.uncertainty.max, uncertainty.max],
  ] as const) {
    await expect(cells(scope, heading, title)).toHaveText([scoreText(mine), scoreText(theirs)]);
  }
}

async function expectTypes(report: Page, { inside }: ZoneAnalysis): Promise<void> {
  const scope = region(report, "유형별 결과");
  const caption = "유형별 위험도(구역 안)";
  await expect(scope.getByRole("table", { name: caption, exact: true }).locator("tbody tr")).toHaveCount(inside.types.length);
  for (const type of inside.types) {
    await expect(cells(scope, caption, type.name)).toHaveText([scoreText(type.mean), scoreText(type.max)]);
  }
}

async function expectHeritage(report: Page, analysis: ZoneAnalysis): Promise<void> {
  const { overlaps, nearby, nearest } = analysis.heritage;
  const { types } = analysis.inside;
  const distance = distanceText(analysis.surroundings.buffer_m);
  const scope = region(report, "지정유산");

  const overlapList = following(scope, "겹치는 지정·보호구역");
  if (overlaps.length === 0) await expect(overlapList).toHaveText("겹치는 지정·보호구역이 없습니다.");
  else {
    const lines = overlaps.map((item) => heritageLines(item, types, `겹친 면적 ${areaText(item.overlap_area_m2)}`));
    await expectItems(overlapList, lines);
  }
  const nearbyList = following(scope, `주변 ${distance} 안`);
  if (nearby.length === 0) await expect(nearbyList).toHaveText(`주변 ${distance} 안에 더 있는 지정·보호구역이 없습니다.`);
  else {
    const byDistance = [...nearby].sort((a, b) => a.distance_m - b.distance_m);
    await expectItems(nearbyList, byDistance.map((item) => heritageLines(item, types, awayText(item.distance_m))));
  }
  if (!nearest) throw new Error("가장 가까운 지정유산이 없습니다.");
  await expectItems(following(scope, "가장 가까운 것"), [heritageLines(nearest, types, awayText(nearest.distance_m))]);
}

/** 입력한 개발 조건과 그 영향 */
async function expectConditions(report: Page, { impact, surroundings }: ZoneAnalysis): Promise<void> {
  const scope = region(report, "개발 조건과 영향");
  const { conditions } = impact;
  const { building_area_m2: building, infrastructure_area_m2: infrastructure, excavation_depth_m: depth } = conditions;
  if (building === null || infrastructure === null || depth === null) throw new Error("넣은 개발 조건이 응답에 없습니다.");
  expect(conditions.development_type).toBe("housing");
  for (const [term, text] of [
    ["개발 유형", "주택"],
    ["건축면적", areaText(building)],
    ["도로·기반시설 면적", areaText(infrastructure)],
    ["지상 층수", `${conditions.floors_above}층`],
    ["지하 층수", `${conditions.floors_below}층`],
    ["굴착 깊이", `${depth}m`],
    ["주변 거리", distanceText(surroundings.buffer_m)],
  ] as const) {
    await expect(value(scope, term)).toHaveText(text);
  }
  await expect(scope.getByText("층수는 계산에 쓰지 않았습니다.", { exact: true })).toBeVisible();
  await expect(scope.getByText("입력한 조건과 도형의 면적만 비교한 가정 기반 계산입니다.", { exact: true })).toBeVisible();

  const { min, max } = impact.excavation_in_high_risk_m2;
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

/** 확인할 사항 네 가지와 근거 법령. 종이에서 찾아갈 수 있게 법령 주소도 글자로 적는다. */
async function expectChecks(report: Page, analysis: ZoneAnalysis): Promise<void> {
  const scope = region(report, "확인할 사항과 근거 법령");
  const items = scope.locator("xpath=./ul/li");
  expect(analysis.checks).toHaveLength(4);
  await expect(items).toHaveCount(4);
  for (const [index, check] of analysis.checks.entries()) {
    const item = items.nth(index);
    await expect(item.locator("p")).toHaveText([`${CHECK_STATUS_TEXT[check.status]} ${check.title}`, check.detail]);
    const links = item.getByRole("link");
    await expect(links).toHaveText(check.laws.map((law) => law.title));
    for (const [at, law] of check.laws.entries()) {
      await expect(links.nth(at)).toHaveAttribute("href", law.url);
      await expect(item.getByText(law.url, { exact: true })).toBeVisible();
    }
  }
  await expect(scope.getByText(`법령 확인일 ${dateText(analysis.law_checked_on)}`, { exact: true })).toBeVisible();
}

/** 사용한 자료의 이름, 필수 고지, 수집일 */
async function expectSources(report: Page, { source_ids: ids }: ZoneAnalysis, meta: Meta): Promise<void> {
  const items = region(report, "사용한 자료와 출처").locator("xpath=./ul/li");
  await expect(items).toHaveCount(ids.length);
  for (const [index, id] of ids.entries()) {
    const source = meta.sources.find((item) => item.dataset_id === id);
    if (!source) throw new Error(`분석 정보에 없는 자료입니다: ${id}`);
    const retrieved = source.retrieved_at ? `수집 ${dateText(source.retrieved_at)}` : "수집 기록 없음";
    await expect(items.nth(index).locator("p")).toHaveText([source.title, ...source.attribution, retrieved]);
  }
}

/** 한계 목록과 검증 요약의 수치 */
async function expectLimits(report: Page, { limitations }: ZoneAnalysis, meta: Meta): Promise<void> {
  const scope = region(report, "한계와 검증 요약");
  await expect(scope.locator("xpath=./ul[1]/li")).toHaveText([...limitations]);
  const { validation } = meta;
  if (!validation) throw new Error("이 분석에는 검증 결과가 없습니다.");
  const proximity = validation.comparisons.find((item) => item.key === "proximity_only");
  const far = captured(validation.by_distance.find((item) => item.buffer_m === 5000)?.full, 15);
  for (const result of [captured(validation.captured, 15), captured(proximity?.captured, 15), far]) {
    const { site_percent: site, low, high } = result;
    if (site === null || low === null || high === null) throw new Error("검증 수치가 비어 있습니다.");
    const shown = `${percentText(site)}(${validation.interval_percent}% 범위 ${intervalText(low, high)})`;
    await expect(scope).toContainText(shown);
  }
  if (far.site_percent !== null && far.site_percent < 15) await expect(scope).toContainText("무작위(15.0%)보다 낮습니다");
}

/** 분석 시점과 버전, 데이터 상태 */
async function expectInfo(report: Page, { analysis, analyzed_at }: ZoneAnalysis, createdAt: string): Promise<void> {
  const scope = region(report, "분석 정보");
  for (const [term, text] of [
    ["분석 ID", analysis.analysis_id],
    ["모델 버전", analysis.model_version],
    ["데이터 상태", STATUS_TEXT[analysis.data_status]],
    ["분석 시각", dateTimeText(analyzed_at)],
    ["문서를 만든 시각", dateTimeText(createdAt)],
  ] as const) {
    await expect(value(scope, term)).toHaveText(text);
  }
  if (analysis.data_status !== "real") {
    await expect(report.locator("article header").getByText(STATUS_TEXT[analysis.data_status], { exact: true })).toBeVisible();
  }
  await expect(report.getByText("이 보고서는 이전 분석으로 만들었습니다.", { exact: true })).toHaveCount(0);
}

/** 지도 그림이 680×440을 두 배 화소로 그린 PNG이고, 위험도 색과 구역 선이 있다. */
async function expectMapPicture(report: Page, basemap: ReportOptions["basemap"]): Promise<void> {
  const scope = region(report, "지도");
  const image = scope.getByRole("img", { name: /^분석한 구역과 그 주변의 종합 위험도 5단계/ });
  await expect(image).toBeVisible();
  const { size, source } = await image.evaluate((element: HTMLImageElement) => ({
    size: [element.naturalWidth, element.naturalHeight],
    source: element.src,
  }));
  expect(size).toEqual([1360, 880]);
  expect(source.startsWith("data:image/png;base64,")).toBe(true);
  const png = decodePng(Buffer.from(source.slice(source.indexOf(",") + 1), "base64"));
  const line = hexToRgb(ZONE_LINE_COLOR);
  let sampled = 0;
  let warm = 0;
  let outline = 0;
  for (let y = 0; y < png.height; y += 2) {
    for (let x = 0; x < png.width; x += 2) {
      const color = png.pixel(x, y);
      sampled += 1;
      // 위험도 색(주황 계열). 배경지도와 단색 배경에는 없는 색이다.
      if (color.r - color.b >= 30 && color.r > color.g && color.g > color.b) warm += 1;
      if (isClose(color, line, 24)) outline += 1;
    }
  }
  const measured = `주황 ${((warm / sampled) * 100).toFixed(1)}%, 구역 선 ${outline}점`;
  expect(warm / sampled, measured).toBeGreaterThan(0.2);
  expect(outline, measured).toBeGreaterThan(200);
  await expect(scope.getByRole("list", { name: "지도 기호" })).toContainText("분석 구역");
  await expect(scope).toContainText("지도 출처:");
  const missing = scope.getByText("배경지도를 받지 못해 분석 결과만 그렸습니다.", { exact: true });
  if (basemap === "blocked") await expect(missing).toBeVisible();
  else await expect(missing).toHaveCount(0);
}

/** 세 지표를 합친 값을 만들지 않는다. 지도 범례의 "종합 위험도"는 지표 이름이라 항목 이름과 제목만 본다. */
async function expectNoCombinedScore(report: Page): Promise<void> {
  const labels = await report.locator("dt, th, h2, h3, caption").allTextContents();
  expect(labels.length).toBeGreaterThan(20);
  expect(labels.filter((label) => /종합|합산|합친|통합|총점/.test(label))).toEqual([]);
}

/** 작성자 의견과 쪽마다의 머리글이 인쇄에 나오고, 화면의 @page 규칙으로 A4 두 쪽 이상이 된다. */
async function expectPrint(report: Page, { analysis }: ZoneAnalysis, pdfPath: string): Promise<void> {
  await report.getByRole("textbox", { name: "의견을 적어 주세요. 저장하지 않습니다.", exact: true }).fill(NOTE);
  await report.emulateMedia({ media: "print" });
  await expect(report.locator('[data-part="note-print"]')).toHaveText(NOTE);
  const running = `${DOCUMENT_NAME} · 참고 자료, 법적 효력 없음 · ${STATUS_TEXT[analysis.data_status]}`;
  await expect(report.locator("article > table > thead")).toHaveText(running);
  await report.emulateMedia({ media: null });

  // 쪽 크기를 넘기지 않아야 화면의 @page(A4 세로)가 그대로 쓰인다. 쪽마다 MediaBox가 하나씩 있다.
  const pdf = (await report.pdf({ path: pdfPath, preferCSSPageSize: true })).toString("latin1");
  const boxes = [...pdf.matchAll(/\/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)\s*\]/g)];
  expect(boxes.length).toBeGreaterThanOrEqual(2);
  for (const [, width, height] of boxes) {
    expect(Number(width)).toBeCloseTo(595, 0);
    expect(Number(height)).toBeCloseTo(842, 0);
  }
}

/** 8. 보고서를 열어 확인하고 PDF로 저장한다. */
export async function checkDemoReport(page: Page, { analysis }: Analyzed, meta: Meta, options: ReportOptions): Promise<void> {
  const report = await openReport(page);
  const createdAt = await expectAddressAndTitle(report, analysis, options.origin);
  await expectTarget(report, analysis);
  await expectOpinion(report, analysis);
  await expectMetrics(report, analysis);
  await expectSurroundings(report, analysis);
  await expectTypes(report, analysis);
  await expectHeritage(report, analysis);
  await expectConditions(report, analysis);
  await expectChecks(report, analysis);
  await expectSources(report, analysis, meta);
  await expectLimits(report, analysis, meta);
  await expectInfo(report, analysis, createdAt);
  await expectMapPicture(report, options.basemap);
  await expectNoCombinedScore(report);
  await expectPrint(report, analysis, options.pdfPath);
  await report.close();
}

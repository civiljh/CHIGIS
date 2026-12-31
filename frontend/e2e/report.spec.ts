/**
 * 인쇄용 사전 검토 보고서: 구역 화면의 "보고서 보기"로 새 탭에서 연다.
 * 분석 정보, 지도 파일, 배경지도, 구역 분석은 모두 시험용 자료(data_status "simulated", 지어낸 유산 이름과 수치)다.
 * 실제 분석이 아니고 좌표도 지어낸 곳이다. 새 탭의 요청까지 가짜 자료로 답하도록 context에 건다.
 */
import { expect, test, type BrowserContext, type Locator, type Page } from "@playwright/test";
import type { ZoneAnalysis, ZoneRequest } from "../src/lib/api";
import { DEFAULT_OPACITY } from "../src/lib/map/layer-specs";
import { PALETTES } from "../src/lib/metrics";
import { MAP_PICTURE } from "../src/lib/report/map-picture";
import { reportKo as reportMessages } from "../src/lib/report/messages.ko";
import { dataStatusKo as DATA_STATUS_LABELS } from "../src/lib/zone/messages.ko";
import { makeZoneAnalysis } from "../src/test-utils/api-fixtures";
import {
  BASEMAP_HOST,
  centerOf,
  expectMapState,
  FAKE_BACKGROUND,
  FAKE_STYLE,
  FALLBACK_BACKGROUND,
  FIXTURE_META,
  fixtureCell,
  serveAnalysisFixtures,
  type AnalysisFixtures,
} from "./helpers";
import { hexToRgb, isClose, type Rgb } from "./png";

/** 위험도 97점(매우 높음)인 시험용 격자. 한 변이 4km쯤이라 작은 구역의 그림은 이 격자 안에 다 들어온다. */
const CELL = fixtureCell(4, 0);
const CENTER = centerOf(CELL);
const ZONE_SIDE_M = "200";
const RISK_CLASSES = FIXTURE_META.metrics.find((metric) => metric.key === "risk")!.classes;
const CELL_LEVEL = [...RISK_CLASSES].reverse().find((item) => CELL.values.risk >= item.min)!.level;
const ZONE_LINE = hexToRgb("#0a6652");
const WHITE = hexToRgb("#ffffff");

/** 지도처럼 격자를 바탕 위에 반투명하게 칠한 색 */
function seenOn(background: string): Rgb {
  const top = hexToRgb(PALETTES.risk[CELL_LEVEL - 1]!);
  const under = hexToRgb(background);
  const mix = (a: number, b: number) => Math.round(a * DEFAULT_OPACITY + b * (1 - DEFAULT_OPACITY));
  return { r: mix(top.r, under.r), g: mix(top.g, under.g), b: mix(top.b, under.b) };
}

/** 보낸 구역에 맞춘 시험용 응답. 분석 ID를 시험용 분석 정보와 맞춰 "이전 분석" 안내가 나오지 않게 한다. */
function analysisFor({ name, geometry }: ZoneRequest): ZoneAnalysis {
  const points = geometry.coordinates[0]!;
  const lons = points.map(([lon]) => lon);
  const lats = points.map(([, lat]) => lat);
  const bounds = [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)] as const;
  const { zone } = makeZoneAnalysis();
  return makeZoneAnalysis({ analysis: FIXTURE_META.analysis, zone: { ...zone, name, bounds, center: CENTER } });
}

async function serveFixtures(context: BrowserContext): Promise<AnalysisFixtures> {
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: FAKE_STYLE }));
  // helpers의 함수는 Page를 받지만 route만 쓴다. 새 탭의 요청까지 가로채려면 context에 걸어야 한다.
  const fixtures = await serveAnalysisFixtures(context as unknown as Page);
  await context.route(
    (url) => url.pathname === "/api/v1/zones/analyze",
    (route) => route.fulfill({ json: analysisFor(route.request().postDataJSON() as ZoneRequest) }),
  );
  return fixtures;
}

/** 좌표로 구역을 만들어 분석까지 한다. */
async function analyzeZone(page: Page): Promise<void> {
  await page.goto("/");
  await expectMapState(page, "ready");
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "개발 구역" });
  await panel.getByRole("button", { name: "좌표로 만들기" }).click();
  await panel.getByLabel("중심 경도").fill(CENTER.lon.toFixed(6));
  await panel.getByLabel("중심 위도").fill(CENTER.lat.toFixed(6));
  await panel.getByLabel("가로(동서, m)").fill(ZONE_SIDE_M);
  await panel.getByLabel("세로(남북, m)").fill(ZONE_SIDE_M);
  await panel.getByRole("button", { name: "사각형 만들기" }).click();
  await panel.getByLabel("개발 유형").selectOption("housing");
  await panel.getByRole("button", { name: /^분석/ }).click();
  await expect(panel.getByRole("region", { name: "분석 결과" })).toBeVisible();
}

async function openReport(page: Page): Promise<Page> {
  const opened = page.context().waitForEvent("page");
  await page.getByRole("link", { name: reportMessages.link.label }).click();
  return opened;
}

const printButton = (report: Page): Locator => report.getByRole("button", { name: reportMessages.screen.print });
const picture = (report: Page): Locator => report.locator("figure img");

/** 그림의 비율 좌표(0–1)에 있는 화소 */
function picturePixels(report: Page, points: readonly (readonly [number, number])[]): Promise<Rgb[]> {
  return picture(report).evaluate(async (image: HTMLImageElement, at) => {
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const context = canvas.getContext("2d")!;
    context.drawImage(image, 0, 0);
    return at.map(([x, y]) => {
      const pixel = context.getImageData(Math.floor(x * canvas.width), Math.floor(y * canvas.height), 1, 1).data;
      return { r: pixel[0]!, g: pixel[1]!, b: pixel[2]! };
    });
  }, points);
}

/** 구역 밖 세 곳과 구역 안 한 곳. 200m 구역은 그림 가운데의 너비 10%, 높이 16%쯤을 차지한다. */
const AROUND_AND_INSIDE = [
  [0.2, 0.5],
  [0.8, 0.5],
  [0.5, 0.15],
  [0.5, 0.5],
] as const;

let fixtures: AnalysisFixtures;

test.beforeEach(async ({ context }) => {
  fixtures = await serveFixtures(context);
});

test("1. '보고서 보기'로 새 탭에 열면 필수 항목과 지도 그림이 있고, 주소와 제목에는 위치와 이름이 없다", async ({ page }) => {
  await analyzeZone(page);
  const report = await openReport(page);
  await expect(printButton(report)).toBeEnabled({ timeout: 30_000 });

  await expect(report.getByRole("heading", { level: 1, name: reportMessages.documentName })).toBeVisible();
  const { target, map, warnings, recommendation, risk, confidence, uncertainty } = reportMessages;
  const { surroundings, types, heritage, conditions, checks, sources, limits, info, note } = reportMessages;
  const sections = [target, map, warnings, risk, confidence, uncertainty, types, heritage, conditions, checks];
  const headings = [...sections, sources, limits, info, note].map((section) => section.heading);
  // 주변 비교의 제목에는 분석한 주변 거리(시험용 응답은 500m)가 들어간다.
  for (const name of [...headings, recommendation.title, surroundings.heading("500m")]) {
    await expect(report.getByRole("heading", { level: 2, name, exact: true })).toBeVisible();
  }
  await expect(report.getByRole("article").getByText("구역 1", { exact: true })).toBeVisible();
  await expect(report.getByRole("article").getByText(DATA_STATUS_LABELS.simulated, { exact: true }).first()).toBeVisible();
  await expect(report.getByText(reportMessages.previousAnalysis)).toHaveCount(0);
  await expect(report.getByText("근거 부족")).toHaveCount(0);

  // 주소와 문서 제목(PDF 파일 이름)은 방문 기록에 남으므로 좌표, 격자 ID, 구역 이름을 넣지 않는다.
  expect(report.url()).toMatch(/\/report\/#[a-z2-7]{8}$/);
  const title = await report.title();
  expect(title).toContain(reportMessages.documentName);
  for (const secret of ["구역 1", CENTER.lon.toFixed(2), CENTER.lat.toFixed(2), "100m_"]) {
    expect(decodeURIComponent(report.url())).not.toContain(secret);
    expect(title).not.toContain(secret);
  }

  const size = await picture(report).evaluate((image: HTMLImageElement) => [image.naturalWidth, image.naturalHeight]);
  expect(size).toEqual([MAP_PICTURE.width * MAP_PICTURE.pixelRatio, MAP_PICTURE.height * MAP_PICTURE.pixelRatio]);
  const seen = seenOn(FAKE_BACKGROUND);
  for (const pixel of await picturePixels(report, AROUND_AND_INSIDE)) {
    expect(isClose(pixel, seen), `화소 ${JSON.stringify(pixel)}, 기대 ${JSON.stringify(seen)}`).toBe(true);
  }
  // 구역의 왼쪽 변을 가로지르는 줄에 청록 선과 흰 테두리가 있다.
  const strip = Array.from({ length: 69 }, (_, i) => [(272 + i) / MAP_PICTURE.width, 0.5] as const);
  const across = await picturePixels(report, strip);
  expect(across.some((pixel) => isClose(pixel, ZONE_LINE, 30))).toBe(true);
  expect(across.some((pixel) => isClose(pixel, WHITE, 30))).toBe(true);

  await report.setViewportSize({ width: 360, height: 740 });
  expect(await report.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("1-2. 알려진 유산에서 먼 구역은 분석 결과와 보고서의 '위험도'에 '근거 부족'을 적는다", async ({ page, context }) => {
  const warnings = [{ code: "far_from_known_sites", message: "시험용: 가장 가까운 지정·보호구역이 3km보다 멉니다." }];
  await context.route(
    (url) => url.pathname === "/api/v1/zones/analyze",
    (route) => route.fulfill({ json: { ...analysisFor(route.request().postDataJSON() as ZoneRequest), warnings } }),
  );
  await analyzeZone(page);
  const result = page.getByRole("region", { name: "분석 결과" });
  const inResult = result.locator('xpath=.//section[h3[normalize-space(.)="위험도"]]');
  await expect(inResult.getByText("근거 부족", { exact: true })).toBeVisible();

  const report = await openReport(page);
  const inReport = report.getByRole("region", { name: reportMessages.risk.heading, exact: true });
  await expect(inReport.getByText("근거 부족", { exact: true })).toBeVisible();
  await report.emulateMedia({ media: "print" });
  await expect(inReport.getByText("근거 부족", { exact: true })).toBeVisible();
});

test("2. 배경지도를 받지 못하면 단색 배경에 분석 결과를 그리고 그렇게 적는다", async ({ page, context }) => {
  await analyzeZone(page);
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.abort("internetdisconnected"));
  const report = await openReport(page);

  await expect(report.getByText(reportMessages.map.basemapMissing)).toBeVisible({ timeout: 30_000 });
  const [pixel] = await picturePixels(report, [[0.2, 0.5]]);
  expect(isClose(pixel!, seenOn(FALLBACK_BACKGROUND))).toBe(true);
});

test("3. 위험도 타일을 받지 못하면 그림 대신 이유를 적고 인쇄는 할 수 있다", async ({ page }) => {
  await analyzeZone(page);
  fixtures.setTiles(false);
  const report = await openReport(page);

  const { unavailable, reasons } = reportMessages.map;
  await expect(report.getByText(`${unavailable} ${reasons.layers}`)).toBeVisible({ timeout: 30_000 });
  await expect(picture(report)).toHaveCount(0);
  await expect(printButton(report)).toBeEnabled();
});

test("4. PDF로 저장하면 A4 두 쪽 이상이다", async ({ page }) => {
  await analyzeZone(page);
  const report = await openReport(page);
  await expect(printButton(report)).toBeEnabled({ timeout: 30_000 });

  // 화면의 @page 규칙(A4 세로)으로 만든다. 쪽마다 MediaBox가 하나씩 있다.
  const pdf = (await report.pdf({ preferCSSPageSize: true })).toString("latin1");
  const boxes = [...pdf.matchAll(/\/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)\s*\]/g)];
  expect(boxes.length).toBeGreaterThanOrEqual(2);
  for (const [, width, height] of boxes) {
    // A4(210×297mm)는 595×842pt다.
    expect(Number(width)).toBeCloseTo(595, 0);
    expect(Number(height)).toBeCloseTo(842, 0);
  }
});

test("5. 자료가 없는 주소는 안내를 보인다", async ({ page }) => {
  // 해시만 다른 주소로 가면 화면을 다시 읽지 않아 앞의 안내가 남는다. 해시가 있는 주소를 먼저 연다.
  for (const path of ["/report/#abcdefgh", "/report/"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { name: reportMessages.screen.missingHeading })).toBeVisible();
    await expect(page.getByRole("link", { name: reportMessages.screen.back })).toBeVisible();
  }
});

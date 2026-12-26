/**
 * 개발 구역, 구역 비교, 보고서, 자료 품질, 유산의 관계 화면의 영어 (I18N-001B).
 * 처음 화면은 영어다. 서버 글은 영어로 옮긴 시험용 응답으로 대신하고(지어낸 값, data_status "simulated"),
 * 실제 서버의 영어는 병합 뒤에 따로 확인한다.
 * `CHIGIS_SHOTS_DIR`가 있으면 영어 화면을 찍고, 한국어로 표시한 원문을 적어 둔다.
 */
import { writeFileSync } from "node:fs";
import { expect, test, type BrowserContext, type Locator, type Page, type Route } from "@playwright/test";
import type { ZoneRequest } from "../src/lib/api";
import { compareEn } from "../src/lib/compare/messages.en";
import { writeAddress } from "../src/lib/graph/address";
import { graphEn } from "../src/lib/graph/messages.en";
import { graphKo } from "../src/lib/graph/messages.ko";
import { SITE, makeGraphResult } from "../src/lib/graph/testing";
import { qualityEn } from "../src/lib/quality/messages.en";
import { qualityKo } from "../src/lib/quality/messages.ko";
import { reportEn } from "../src/lib/report/messages.en";
import { reportKo } from "../src/lib/report/messages.ko";
import { zoneEn } from "../src/lib/zone/messages.en";
import { zoneKo } from "../src/lib/zone/messages.ko";
import { makeDataset, makeQualityCheck, makeZoneAnalysis, qualityOf } from "../src/test-utils/api-fixtures";
import {
  BASEMAP_HOST,
  FAKE_STYLE,
  FIXTURE_META,
  centerOf,
  expectMapState,
  fixtureCell,
  serveAnalysisFixtures,
} from "./helpers";

// 저장해 둔 언어 없이 시작한다(처음 화면은 영어).
test.use({ storageState: { cookies: [], origins: [] } });

const SWITCH = "EN KO 한국어 (Korean)";
const SHOTS = process.env["CHIGIS_SHOTS_DIR"];
const WIDTHS = [1440, 1024, 390, 360] as const;
const CELL = fixtureCell(4, 0);
const CENTER = centerOf(CELL);
const GRAPH = makeGraphResult({ analysis_id: FIXTURE_META.analysis.analysis_id });

/** 시험용 글의 영어. 낱말은 서버의 낱말표를 따른다. 표에 없는 글(필수 고지 문구, 설명문)은 한국어로 온다. */
const ENGLISH: Record<string, string> = {
  "매우 낮음": "Very low",
  낮음: "Low",
  보통: "Moderate",
  높음: "High",
  "매우 높음": "Very high",
  "고분·묘": "Tombs",
  불교유산: "Buddhist heritage",
  "성곽·관아": "Fortresses and government offices",
  "생활·생산·기타": "Settlement, production and other",
  "종합 위험도": "Overall risk",
  "데이터 신뢰도": "Data confidence",
  "예측 불확실성": "Prediction uncertainty",
  "시험용 설명": "Sample description",
  경주시: "Gyeongju",
  "시험용 한계 문장입니다.": "Sample limitation sentence.",
  "시험용 자료": "Sample dataset",
  지질: "Geology",
  "시험용 지질 자료가 없는 이유입니다.": "Sample reason why geology data is missing.",
  "시험용 유산 1": "Sample heritage site 1",
  "시험용 유산 2": "Sample heritage site 2",
  사적: "Historic Site",
  보물: "Treasure",
  신라: "Silla",
  통일신라: "Unified Silla",
  표고: "Elevation",
  경사: "Slope",
  "가장 가까운 하천까지 거리": "Distance to the nearest stream",
  "시험용 확인 사항 1": "Sample check 1",
  "시험용 확인 사항 2": "Sample check 2",
  "시험용 확인 사항 3": "Sample check 3",
  "시험용 확인 사항 4": "Sample check 4",
  "시험용 설명입니다.": "Sample explanation.",
  "시험용 법령 조항": "Sample law provision",
  "시험용 권고 문장입니다.": "Sample recommendation sentence.",
  "시험용 권고 설명입니다.": "Sample recommendation note.",
  "구역에 분석하지 않은 수면이 1,340㎡ 있습니다.": "1,340 m² of water inside the zone was not analyzed.",
  // 자료 품질
  "시험용 표고": "Sample elevation data with a rather long dataset name to check wrapping",
  "시험용 지형도": "Sample topographic maps",
  "시험 제공 기관": "Sample provider",
  "시험용 이용 조건 원문입니다.": "Sample terms of use.",
  "시험용 주의 사항입니다.": "Sample notes.",
  "시험용 통과 검사 문장입니다.": "Sample passing check.",
  "시험용 경고 검사 문장입니다.": "Sample warning check.",
  "1건 이상": "at least 1 record",
  화소: "pixels",
  장: "sheets",
  "… 외 4건": "… and 4 more",
  // 유산의 관계
  가온왕: "King Gaon",
  나래대사: "Master Narae",
  "시험용 가온사": "Sample Gaon Temple",
  먼마을사: "Faraway Temple",
  "시험용 기록": "Sample Record",
  왕: "King",
  승려: "Monk",
  시험나라: "Sample kingdom",
  "시험 고을": "Sample town",
  "시험 문서": "Sample document",
  "시험 종목": "Sample designation",
  "천연 시험": "Sample natural monument",
  "시험 시대": "Sample era",
  "시험 시대 8세기": "Sample era, 8th century",
  "시험용 읽는 법 문장입니다.": "Sample reading guide sentence.",
  가온: "Gaon",
  나래: "Narae",
  ...Object.fromEntries(GRAPH.heritage.map((site, at) => [site.name, `Sample site ${at + 1}`])),
};

/** 서버처럼 글을 옮기고, 옮긴 유산·이름에는 원래 한국어 이름(`name_ko`)을 함께 둔다. 문장(`sentences`)은 원문이다. */
function toEnglish(value: unknown): unknown {
  if (typeof value === "string") return ENGLISH[value] ?? value;
  if (Array.isArray(value)) return value.map(toEnglish);
  if (value === null || typeof value !== "object") return value;
  const source = value as Record<string, unknown>;
  const result = Object.fromEntries(Object.entries(source).map(([key, item]) => [key, toEnglish(item)]));
  const named = "code" in source || "id" in source || "count" in source;
  if (named && typeof source["name"] === "string" && source["name"] !== result["name"]) result["name_ko"] = source["name"];
  return result;
}

const english = (route: Route) => (route.request().headers()["accept-language"] ?? "").startsWith("en");
const reply = (route: Route, body: unknown) => route.fulfill({ json: english(route) ? toEnglish(body) : body });
const at = (path: string) => (url: URL) => url.pathname === path;

/** 서버의 오류 응답(요청한 언어의 문장) */
function fail(route: Route, status: number, code: string, korean: string, translated: string) {
  const message = english(route) ? translated : korean;
  return route.fulfill({ status, json: { error: { code, message, details: null } } });
}

const DATASETS = [
  makeDataset({
    dataset_id: "e2e_fixture",
    record_unit: "화소",
    attribution: ["시험용 출처 표기"],
    quality: qualityOf([
      makeQualityCheck(),
      makeQualityCheck({
        check_id: "area_consistency",
        status: "warn",
        message: "시험용 경고 검사 문장입니다.",
        items: [...Array.from({ length: 12 }, (_, index) => `${"9".repeat(17)} (${index + 1})`), "… 외 4건"],
      }),
    ]),
  }),
  makeDataset({
    dataset_id: "e2e_unused",
    title: "시험용 지형도",
    record_unit: "장",
    fetched: false,
    retrieved_at: null,
    record_count: null,
    quality: null,
  }),
];

function analysisFor({ name, geometry }: ZoneRequest) {
  const points = geometry.coordinates[0]!;
  const lons = points.map(([lon]) => lon);
  const lats = points.map(([, lat]) => lat);
  const bounds = [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)] as const;
  const { zone } = makeZoneAnalysis();
  return makeZoneAnalysis({
    analysis: FIXTURE_META.analysis,
    zone: { ...zone, name, bounds, center: CENTER },
    // 시험용 meta의 자료와 같게 해 보고서의 자료·출처 칸을 채운다.
    source_ids: ["e2e_fixture"],
  });
}

interface Replies {
  meta?: "ready" | "not_ready";
  graph?: "ready" | "not_made" | "not_ready";
  datasets?: "ready" | "failed";
}

/** 화면 언어(`Accept-Language`)에 맞는 시험 응답 */
async function serve(context: BrowserContext, { meta = "ready", graph = "ready", datasets = "ready" }: Replies = {}) {
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: FAKE_STYLE }));
  // helpers의 함수는 Page를 받지만 route만 쓴다. 새 탭의 요청까지 가로채려면 context에 걸어야 한다.
  await serveAnalysisFixtures(context as unknown as Page);
  await context.route(at("/api/v1/meta"), (route) =>
    meta === "ready"
      ? reply(route, FIXTURE_META)
      : fail(
          route,
          503,
          "data_not_ready",
          "분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.",
          "There is no analysis data yet. In the backend folder, run uv run chigis fetch and then uv run chigis build.",
        ),
  );
  await context.route(at("/api/v1/zones/analyze"), (route) =>
    reply(route, analysisFor(route.request().postDataJSON() as ZoneRequest)),
  );
  await context.route(at("/api/v1/datasets"), (route) =>
    datasets === "ready"
      ? reply(route, { datasets: DATASETS })
      : fail(route, 500, "internal_error", "시험용 실패 안내입니다.", "Sample failure message."),
  );
  await context.route(at("/api/v1/features"), (route) =>
    route.fulfill({ json: { georef: "missing", graph: "available", oldmap: "missing", embedding: "missing" } }),
  );
  await context.route(at("/api/v1/graph"), (route) => {
    if (graph === "not_ready") {
      return fail(route, 503, "data_not_ready", "시험용 안내: 관계 자료를 다시 만들어 주세요.", "Sample notice: make the data again.");
    }
    return reply(route, { available: graph === "ready", result: graph === "ready" ? GRAPH : null });
  });
}

/** `lang="ko"` 밖에 남은 한글: 글, 접근 가능한 이름, 도움말, 자리 표시, 그림 설명 */
function strayHangul(root: Locator): Promise<string[]> {
  return root.evaluate((top) => {
    const HANGUL = /[가-힣ㄱ-ㅎㅏ-ㅣ]/;
    const korean = (element: Element) => element.closest("[lang]")?.getAttribute("lang") === "ko";
    const found: string[] = [];
    const walker = document.createTreeWalker(top, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement!;
      const value = node.textContent ?? "";
      if (HANGUL.test(value) && !korean(parent) && !parent.closest("script, style, noscript")) found.push(value);
    }
    for (const element of [top, ...top.querySelectorAll("*")]) {
      for (const name of ["aria-label", "title", "placeholder", "alt"]) {
        const value = element.getAttribute(name);
        if (value && HANGUL.test(value) && !korean(element)) found.push(`${name}="${value}"`);
      }
    }
    return found;
  });
}

/** 한국어로 표시한 글(원문)을 적어 둔다. 옮기지 않은 화면 문구가 `lang="ko"`에 숨지 않았는지 눈으로 확인한다. */
async function dumpKorean(root: Locator, name: string): Promise<void> {
  if (!SHOTS) return;
  const texts = await root.evaluate((top) => {
    const HANGUL = /[가-힣ㄱ-ㅎㅏ-ㅣ]/;
    const korean = (element: Element) => element.closest("[lang]")?.getAttribute("lang") === "ko";
    const found = new Set<string>();
    const walker = document.createTreeWalker(top, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const value = node.textContent?.trim() ?? "";
      if (HANGUL.test(value) && korean(node.parentElement!)) found.add(value);
    }
    for (const element of [top, ...top.querySelectorAll("*")]) {
      for (const attribute of ["aria-label", "title", "placeholder", "alt"]) {
        const value = element.getAttribute(attribute);
        if (value && HANGUL.test(value) && korean(element)) found.add(`${attribute}="${value}"`);
      }
    }
    return [...found];
  });
  writeFileSync(`${SHOTS}/korean-${name}.txt`, `${texts.join("\n")}\n`);
}

/** 가로로 잘리거나 넘치는 요소. 말줄임표로 줄인 것과 화면 낭독용 글(1px)은 뺀다. */
function clipped(root: Locator): Promise<string[]> {
  return root.evaluate((top) =>
    [top, ...top.querySelectorAll<HTMLElement>("*")]
      .filter((element) => {
        const style = getComputedStyle(element);
        if (style.overflowX === "visible" || style.textOverflow === "ellipsis") return false;
        return element.clientWidth > 1 && element.scrollWidth > element.clientWidth + 1;
      })
      .map((element) => {
        const text = (element.textContent ?? "").slice(0, 60);
        return `${element.tagName} ${element.getAttribute("class") ?? ""} ${element.scrollWidth}>${element.clientWidth} "${text}"`;
      }),
  );
}

const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/** 너비를 바꾼 뒤 미디어 쿼리에 따른 다시 그리기(표 ↔ 목록)를 기다린다. */
async function resize(page: Page, width: number, height: number): Promise<void> {
  await page.setViewportSize({ width, height });
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

/** 영어 화면을 너비마다 보고 가로 넘침과 잘림이 없는지 확인한다. `ready`는 너비를 바꾼 뒤 화면을 다시 갖춘다. */
async function checkWidths(page: Page, root: Locator, name: string, ready?: () => Promise<void>): Promise<void> {
  for (const width of WIDTHS) {
    await resize(page, width, 900);
    await ready?.();
    await expect.poll(() => overflow(page), { message: `${name} ${width}px` }).toBeLessThanOrEqual(0);
    await expect.poll(() => clipped(root), { message: `${name} ${width}px` }).toEqual([]);
    if (SHOTS && (width === 1440 || width === 390)) {
      // 안에서 따로 스크롤하는 패널과 대화상자도 다 보이게 창을 키워 찍는다.
      await resize(page, width, 2600);
      await ready?.();
      await page.screenshot({ path: `${SHOTS}/${name}-${width}.png`, fullPage: true });
    }
  }
  await resize(page, 1440, 900);
  await ready?.();
  await dumpKorean(root, name);
}

const toggle = (page: Page) => page.getByRole("switch", { name: SWITCH });
const htmlLang = (page: Page) => expect(page.locator("html"));
const zonePanel = (page: Page) => page.getByRole("complementary", { name: zoneEn.panel.title });

/** 좌표로 만들기를 펼친다(구역을 만들면 접힌다). */
async function openCoordinates(panel: Locator, title: string): Promise<void> {
  const disclosure = panel.getByRole("button", { name: title });
  if ((await disclosure.getAttribute("aria-expanded")) === "false") await disclosure.click();
}

/** 좌표로 구역을 만들고 개발 유형을 고른다(영어 화면). */
async function makeZone(page: Page, offset: number): Promise<void> {
  const panel = zonePanel(page);
  await openCoordinates(panel, zoneEn.coordinates.title);
  await panel.getByLabel(zoneEn.coordinates.lon).fill((CENTER.lon + offset).toFixed(6));
  await panel.getByLabel(zoneEn.coordinates.lat).fill(CENTER.lat.toFixed(6));
  await panel.getByLabel(zoneEn.coordinates.width).fill("200");
  await panel.getByLabel(zoneEn.coordinates.height).fill("200");
  await panel.getByRole("button", { name: zoneEn.coordinates.create }).click();
  await panel.getByLabel(zoneEn.conditions.type).selectOption("housing");
}

async function analyzeNewZone(page: Page, offset: number): Promise<void> {
  await makeZone(page, offset);
  const panel = zonePanel(page);
  await panel.getByRole("button", { name: zoneEn.conditions.analyze, exact: true }).click();
  await expect(panel.getByRole("region", { name: zoneEn.result.region })).toContainText("Sample recommendation sentence.");
}

async function openZones(page: Page): Promise<Locator> {
  await page.goto("/");
  await expectMapState(page, "ready");
  await htmlLang(page).toHaveAttribute("lang", "en");
  await page.getByRole("banner").getByRole("button", { name: zoneEn.panel.title, exact: true }).click();
  return zonePanel(page);
}

test("개발 구역과 구역 비교: 영어로 시작하고, 언어를 바꿔도 구역과 입력한 값이 남는다", async ({ page, context }) => {
  test.setTimeout(180_000);
  await serve(context);
  const panel = await openZones(page);
  await openCoordinates(panel, zoneEn.coordinates.title);
  await expect(panel).toContainText(zoneEn.list.emptyWithDrawing);
  expect(await strayHangul(panel)).toEqual([]);

  // 분석 실패와 다시 시도
  await context.route(
    at("/api/v1/zones/analyze"),
    (route) => fail(route, 500, "internal_error", "시험용 실패 안내입니다.", "Sample failure message."),
    { times: 1 },
  );
  await makeZone(page, 0);
  await panel.getByRole("button", { name: zoneEn.conditions.analyze, exact: true }).click();
  await expect(panel).toContainText("Sample failure message.");
  expect(await strayHangul(panel)).toEqual([]);
  await panel.getByRole("button", { name: zoneEn.failure.retry }).click();
  const result = panel.getByRole("region", { name: zoneEn.result.region });
  await expect(result).toContainText("Sample recommendation sentence.");

  await analyzeNewZone(page, 0.01);
  expect(await strayHangul(panel)).toEqual([]);
  const ready = async () => {
    if (!(await panel.isVisible())) {
      await page.getByRole("banner").getByRole("button", { name: zoneEn.panel.title, exact: true }).click();
    }
    await expect(panel).toBeVisible();
  };
  await checkWidths(page, panel, "zones", ready);

  await panel.getByRole("button", { name: compareEn.button }).click();
  const dialog = page.getByRole("dialog", { name: compareEn.title });
  await expect(dialog).toContainText("Zone 2");
  expect(await strayHangul(dialog)).toEqual([]);
  await checkWidths(page, dialog, "compare");
  await dialog.getByRole("button", { name: compareEn.close }).click();

  await panel.getByRole("button", { name: zoneEn.drawing.polygon }).click();
  const bar = page.getByRole("region", { name: zoneEn.drawing.bar });
  await expect(bar).toBeVisible();
  expect(await strayHangul(bar)).toEqual([]);
  await bar.getByRole("button", { name: zoneEn.drawing.cancel }).click();
  await expect(bar).toBeHidden();

  // 언어를 바꿔도 만든 구역의 이름과 적던 값은 남고, 서버 문장은 새 언어로 다시 받는다.
  await openCoordinates(panel, zoneEn.coordinates.title);
  await panel.getByLabel(zoneEn.coordinates.width).fill("777");
  await expect(panel.getByRole("button", { name: "Zone 2", exact: true })).toHaveAttribute("aria-pressed", "true");
  await toggle(page).click();
  await htmlLang(page).toHaveAttribute("lang", "ko");
  const korean = page.getByRole("complementary", { name: zoneKo.panel.title });
  await expect(korean.getByLabel(zoneKo.coordinates.width)).toHaveValue("777");
  await expect(korean.getByRole("button", { name: "Zone 1", exact: true })).toBeVisible();
  await expect(korean.getByRole("button", { name: "Zone 2", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(korean.getByRole("region", { name: zoneKo.result.region })).toContainText("시험용 권고 문장입니다.");

  // 다음 번호는 두 언어의 이름을 함께 센다.
  await korean.getByLabel(zoneKo.coordinates.width).fill("200");
  await korean.getByRole("button", { name: zoneKo.coordinates.create }).click();
  await expect(korean.getByRole("button", { name: "구역 3", exact: true })).toBeVisible();

  await toggle(page).click();
  await htmlLang(page).toHaveAttribute("lang", "en");
  await expect(panel.getByRole("button", { name: "구역 3", exact: true })).toBeVisible();
  expect(await strayHangul(panel)).toEqual([]);

  // 분석 뒤에 조건을 고치면 다시 분석하라고 알린다.
  await panel.getByRole("button", { name: "Zone 1", exact: true }).click();
  await expect(result).toContainText("Sample recommendation sentence.");
  await panel.getByLabel(zoneEn.conditions.buffer).fill("600");
  await expect(panel).toContainText(zoneEn.result.stale);
  expect(await strayHangul(panel)).toEqual([]);
});

test("보고서: 영어 문서와 제목, 언어를 바꾸면 새로 고쳐도 남고 되돌릴 수 있다", async ({ page, context }) => {
  test.setTimeout(120_000);
  await serve(context);
  await openZones(page);
  await analyzeNewZone(page, 0);
  const opened = context.waitForEvent("page");
  await zonePanel(page).getByRole("link", { name: reportEn.link.label }).click();
  const report = await opened;

  const main = report.locator("body");
  await htmlLang(report).toHaveAttribute("lang", "en");
  await expect(report.getByRole("heading", { level: 1 })).toContainText(reportEn.documentName);
  await expect(report).toHaveTitle(new RegExp(`^${reportEn.documentName.replace(/[()]/g, "\\$&")} \\d{4}-\\d{2}-\\d{2}$`));
  await expect(report.getByRole("button", { name: reportEn.screen.print })).toBeEnabled({ timeout: 30_000 });
  await expect(main).toContainText("Sample recommendation sentence.");
  // 필수 고지 문구는 원문(한국어)이고 그 언어로 표시한다.
  await expect(report.locator('[lang="ko"]', { hasText: "시험용 출처 표기" }).first()).toBeVisible();
  expect(await strayHangul(main)).toEqual([]);
  await checkWidths(report, main, "report");

  await toggle(report).click();
  await htmlLang(report).toHaveAttribute("lang", "ko");
  await expect(report.getByRole("button", { name: reportKo.screen.print })).toBeEnabled({ timeout: 30_000 });
  await expect(main).toContainText("시험용 권고 문장입니다.");
  await report.reload();
  await htmlLang(report).toHaveAttribute("lang", "ko");
  await expect(report.getByRole("heading", { level: 1 })).toContainText(reportKo.documentName);
  // 제목은 자료가 다 보인 뒤에 한 번만 읽는다. 잠깐 맞았다가 빌드 때의 영어로 되돌아가는 것을 잡는다.
  await expect(report.getByRole("button", { name: reportKo.screen.print })).toBeEnabled({ timeout: 30_000 });
  expect(await report.title()).toMatch(new RegExp(`^${reportKo.documentName.replace(/[()]/g, "\\$&")} \\d{4}-\\d{2}-\\d{2}$`));

  await toggle(report).click();
  await htmlLang(report).toHaveAttribute("lang", "en");
  await expect(main).toContainText("Sample recommendation sentence.");
});

test("보고서: 자료가 없거나 읽지 못할 때도 영어다", async ({ page, context }) => {
  await serve(context);
  await page.goto("/report/#abcdefgh");
  const main = page.locator("body");
  await expect(main).toContainText(reportEn.screen.missingHeading);
  expect(await strayHangul(main)).toEqual([]);
  await page.evaluate(() => localStorage.setItem("chigis.report.v1.abcdefgh", "{"));
  await page.reload();
  await expect(main).toContainText(reportEn.screen.brokenHeading);
  expect(await strayHangul(main)).toEqual([]);
});

test("자료 품질: 영어로 시작하고, 바꾼 언어는 새로 고쳐도 남는다", async ({ page, context }) => {
  await serve(context);
  await page.goto("/quality/");
  const main = page.locator("body");
  await htmlLang(page).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { level: 1, name: qualityEn.title })).toBeVisible();
  await expect(page).toHaveTitle(qualityEn.documentTitle);
  await expect(main).toContainText("pixels");
  for (const button of await page.getByRole("button", { name: new RegExp(qualityEn.details.toggle) }).all()) {
    if ((await button.getAttribute("aria-expanded")) === "false") await button.click();
  }
  expect(await strayHangul(main)).toEqual([]);
  await checkWidths(page, main, "quality");

  await toggle(page).click();
  await expect(page.getByRole("heading", { level: 1, name: qualityKo.title })).toBeVisible();
  await expect(page).toHaveTitle(qualityKo.documentTitle);
  await expect(main).toContainText("시험용 표고");
  await page.reload();
  await htmlLang(page).toHaveAttribute("lang", "ko");
  await expect(page.getByRole("heading", { level: 1, name: qualityKo.title })).toBeVisible();
  await expect(main).toContainText("시험용 표고");
  expect(await page.title()).toBe(qualityKo.documentTitle);

  await toggle(page).click();
  await htmlLang(page).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { level: 1, name: qualityEn.title })).toBeVisible();
});

test("자료 품질: 분석 결과가 없거나 목록을 받지 못할 때도 영어다", async ({ page, context }) => {
  await serve(context, { meta: "not_ready", datasets: "failed" });
  await page.goto("/quality/");
  const main = page.locator("body");
  await expect(main).toContainText("There is no analysis data yet.");
  await expect(main).toContainText("Sample failure message.");
  expect(await strayHangul(main)).toEqual([]);
});

test("유산의 관계: 영어 이름 아래에 한국어 이름을 두고, 두 이름으로 찾는다", async ({ page, context }) => {
  test.setTimeout(120_000);
  await serve(context);
  await page.goto("/graph/");
  const main = page.locator("body");
  await htmlLang(page).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { level: 1, name: graphEn.title })).toBeVisible();
  await expect(page).toHaveTitle(graphEn.documentTitle);
  expect(await strayHangul(main)).toEqual([]);
  await checkWidths(page, main, "graph-overview");

  const finder = page.getByRole("region", { name: graphEn.finder.heading });
  await finder.getByRole("searchbox", { name: graphEn.finder.query }).fill("가온왕");
  await finder.getByRole("link", { name: /King Gaon/ }).first().click();
  const heading = page.getByRole("heading", { level: 2, name: /King Gaon/ });
  await expect(heading).toBeFocused();
  await expect(heading.locator('[lang="ko"]', { hasText: "가온왕" })).toBeVisible();
  await expect(main).toContainText("Original text in Korean");
  expect(await strayHangul(main)).toEqual([]);

  await page.goto(`/graph/${writeAddress(SITE.pagoda)}`);
  await expect(page.getByRole("heading", { level: 2, name: /Sample site 1 / })).toBeVisible();
  expect(await strayHangul(main)).toEqual([]);
  await checkWidths(page, main, "graph-selected");

  await toggle(page).click();
  await htmlLang(page).toHaveAttribute("lang", "ko");
  await expect(page.getByRole("heading", { level: 1, name: graphKo.title })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "유산 시험용 가온사 삼층석탑" })).toBeVisible();
  await page.reload();
  await htmlLang(page).toHaveAttribute("lang", "ko");
  await expect(page.getByRole("heading", { level: 2, name: "유산 시험용 가온사 삼층석탑" })).toBeVisible();
  expect(await page.title()).toBe(graphKo.documentTitle);

  await toggle(page).click();
  await htmlLang(page).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { level: 2, name: /Sample site 1 / })).toBeVisible();
});

for (const state of ["not_made", "not_ready"] as const) {
  test(`유산의 관계: 관계 자료가 없을 때(${state})도 영어다`, async ({ page, context }) => {
    await serve(context, { graph: state });
    await page.goto("/graph/");
    const main = page.locator("body");
    const sentence = state === "not_ready" ? "Sample notice: make the data again." : graphEn.notMade.before.trim();
    await expect(main).toContainText(sentence);
    expect(await strayHangul(main)).toEqual([]);
  });
}

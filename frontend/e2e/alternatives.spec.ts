/**
 * 개발 대안 비교 화면. 분석 정보, 지도 파일, 배경지도, 대안 분석은 모두 시험용 자료(data_status "simulated",
 * 지어낸 유산 이름과 수치)다. 좌표도 지어낸 곳이다.
 */
import { expect, test, type Locator, type Page, type Route } from "@playwright/test";
import type { AlternativeRequest } from "../src/lib/api";
import { makeAlternativeAnalysis } from "../src/test-utils/api-fixtures";
import {
  canvas,
  collectErrors,
  expectMapState,
  FIXTURE_META,
  serveAnalysisFixtures,
  useFakeBasemap,
} from "./helpers";

const ANALYZE = "/api/v1/alternatives/analyze";

/** 굴착 깊이의 합에 따라 굴착 부피가 달라지게 해 차이를 볼 수 있게 한다. 분석 ID는 시험용 분석 정보와 같다. */
function analysisFor(body: AlternativeRequest, language: "ko" | "en") {
  const made = makeAlternativeAnalysis({}, { name: body.name, zoneNames: body.zones.map((zone) => zone.name), language });
  const depths = body.zones.map((zone) => zone.conditions.excavation_depth_m ?? null);
  const known = depths.filter((depth) => depth !== null);
  return {
    ...made,
    analysis: FIXTURE_META.analysis,
    surroundings: { ...made.surroundings, buffer_m: body.buffer_m ?? 500 },
    impact: {
      ...made.impact,
      excavation_volume_m3: known.length > 0 ? known.reduce((sum, depth) => sum + depth, 0) * 10_000 : null,
      zones_without_depth: depths.length - known.length,
    },
    source_ids: ["e2e_fixture"],
  };
}

type Reply = (route: Route, body: AlternativeRequest) => Promise<void>;

const answer = (route: Route, body: AlternativeRequest) => {
  const language = route.request().headers()["accept-language"] === "en" ? "en" : "ko";
  return route.fulfill({ json: analysisFor(body, language) });
};

test.beforeEach(async ({ page }) => {
  await useFakeBasemap(page);
});

/** 분석 요청을 시험용으로 답하고 보낸 값을 모은다. `reply`가 있으면 그것이 답한다. */
async function serve(page: Page, reply: Reply = answer): Promise<AlternativeRequest[]> {
  await serveAnalysisFixtures(page, "ready");
  const requests: AlternativeRequest[] = [];
  await page.route(
    (url) => url.pathname === ANALYZE,
    async (route) => {
      const body = route.request().postDataJSON() as AlternativeRequest;
      requests.push(body);
      await reply(route, body);
    },
  );
  return requests;
}

const square = (lon: number, lat: number) => ({
  type: "Polygon",
  coordinates: [
    [
      [lon, lat],
      [lon + 0.003, lat],
      [lon + 0.003, lat + 0.003],
      [lon, lat + 0.003],
      [lon, lat],
    ],
  ],
});

const zoneForm = (excavationDepth = "") => ({
  developmentType: "housing",
  buildingArea: "",
  infrastructureArea: "",
  floorsAbove: "",
  floorsBelow: "",
  excavationDepth,
  buffer: "500",
});

const LONG_NAME = "가".repeat(50);

function seededZones(names: readonly string[] = ["구역 1", "구역 2"]) {
  return names.map((name, index) => ({
    id: `z-e2e-${index + 1}`,
    name,
    geometry: square(129.2 + index * 0.01, 35.85 + index * 0.005),
    form: zoneForm(index === 0 ? "3" : ""),
  }));
}

/** 지도 화면에서 만든 것처럼 구역을 저장해 두고 이 화면을 연다. */
async function openWithZones(page: Page, zones = seededZones()): Promise<void> {
  await page.goto("/alternatives/");
  await page.evaluate(
    (saved) => window.localStorage.setItem("chigis.zones.v1", JSON.stringify({ version: 1, zones: saved })),
    zones,
  );
  await page.reload();
  await expect(page.getByRole("checkbox", { name: zones[0]!.name })).toBeVisible();
}

const zonePanel = (page: Page): Locator => page.getByRole("complementary", { name: "개발 구역" });
const region = (page: Page): Locator => page.getByRole("region", { name: "대안 비교표" });
const headers = (page: Page): Locator => region(page).getByRole("table").locator("thead th[scope=col]");
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const overflow = (page: Page): Promise<number> =>
  page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

/** 지도 화면의 개발 구역 패널을 연다. 다녀온 뒤에는 열어 둔 채일 수 있다. */
async function openZonePanel(page: Page): Promise<void> {
  await expectMapState(page, "ready");
  if (!(await zonePanel(page).isVisible())) {
    await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  }
  await expect(zonePanel(page)).toBeVisible();
}

/** 지도 화면의 좌표 입력으로 구역을 만들고 개발 유형(과 깊이)을 넣는다. */
async function createZone(page: Page, lon: string, lat: string, depth = ""): Promise<void> {
  const panel = zonePanel(page);
  const toggle = panel.getByRole("button", { name: "좌표로 만들기" });
  if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
  await panel.getByLabel("중심 경도").fill(lon);
  await panel.getByLabel("중심 위도").fill(lat);
  await panel.getByLabel("가로(동서, m)").fill("300");
  await panel.getByLabel("세로(남북, m)").fill("300");
  await panel.getByRole("button", { name: "사각형 만들기" }).click();
  await panel.getByLabel("개발 유형").selectOption("housing");
  if (depth) await panel.getByLabel("굴착 깊이(m)").fill(depth);
}

/** 고르기에서 두 구역을 골라 첫 계획과 대안을 만든다. */
async function createFirst(page: Page, names: readonly string[] = ["구역 1", "구역 2"]): Promise<void> {
  for (const name of names) await page.getByRole("checkbox", { name, exact: true }).check();
  await button(page, "첫 대안 만들기").click();
  // 좁은 화면에는 표가 없으므로 두 모양에 모두 있는 머리글의 단추를 기다린다.
  await expect(button(page, "지도에서 보기: 대안 A")).toBeVisible();
}

/** 고치기 대화상자의 "모든 구역에 같은 조건 넣기"로 깊이를 바꾼다. */
async function setDepth(page: Page, alternative: string, depth: string): Promise<void> {
  await button(page, `고치기: ${alternative}`).click();
  const dialog = page.getByRole("dialog", { name: `${alternative} 고치기` });
  const bulk = dialog.getByRole("region", { name: "모든 구역에 같은 조건 넣기" });
  await bulk.getByLabel("굴착 깊이(m)").fill(depth);
  await bulk.getByRole("button", { name: "모든 구역에 넣기" }).click();
  await expect(bulk.getByRole("status")).toHaveText("구역 2개에 넣었습니다.");
  await dialog.getByRole("button", { name: "닫기" }).click();
  await expect(button(page, `고치기: ${alternative}`)).toBeFocused();
}

async function analyze(page: Page, count: number): Promise<void> {
  await button(page, `분석 (${count}개)`).click();
  await expect(page.getByText("분석을 마쳤습니다.")).toBeVisible();
}

test("구역을 만들지 않고도 예시 계획을 열어 분석하면 대안 셋이 나란히 보인다", async ({ page }) => {
  const errors = collectErrors(page);
  const requests = await serve(page);
  await page.goto("/alternatives/");
  await button(page, "예시 계획 열기").click();

  await expect(page.getByText("예시 계획을 열었습니다. ‘분석’을 누르면 값을 계산합니다.")).toBeVisible();
  await expect(button(page, "분석 (3개)")).toBeFocused();
  await expect(button(page, "예시 계획 열기")).toHaveCount(0);
  expect(requests).toEqual([]);

  await analyze(page, 3);
  expect(requests.map((body) => [body.name, body.zones.length, body.buffer_m])).toEqual([
    ["두 구역을 함께", 2, 500],
    ["구역 2를 옮긴 안", 2, 500],
    ["구역 1만", 1, 500],
  ]);
  await expect(headers(page)).toHaveText(["항목", "두 구역을 함께기준안", "구역 2를 옮긴 안", "구역 1만"]);
  expect(errors).toEqual({ pageErrors: [], consoleErrors: [] });
});

test("구역 둘로 대안을 만들어 견주고, 버전과 파일로 남기며, 새로 고치고 지도에 다녀와도 그대로다", async ({ page }) => {
  const errors = collectErrors(page);
  const requests = await serve(page);
  await page.goto("/");
  await openZonePanel(page);
  await createZone(page, "129.2000", "35.8500", "3");
  await createZone(page, "129.2100", "35.8550");
  await zonePanel(page).getByRole("link", { name: "구역을 묶어 대안으로 비교하기" }).click();

  await expect(page).toHaveURL(/\/alternatives\/$/);
  await expect(page).toHaveTitle("개발 대안 비교 · CHIGIS");
  await createFirst(page);
  await expect(headers(page)).toHaveText(["항목", "대안 A기준안아직 분석하지 않음"]);
  await expect(button(page, "지도에서 보기: 대안 A")).toBeFocused();
  await expect(canvas(page)).toBeVisible();

  await button(page, "복제: 대안 A").click();
  await setDepth(page, "대안 B", "5");
  await analyze(page, 2);
  expect(requests.map((body) => [body.name, body.zones.map((zone) => zone.conditions.excavation_depth_m)])).toEqual([
    ["대안 A", [3, null]],
    ["대안 B", [5, 5]],
  ]);
  await expect(headers(page)).toHaveText(["항목", "대안 A기준안", "대안 B"]);
  await expect(region(page).getByText("30,000㎥")).toBeVisible();
  await expect(region(page).getByText("+70,000㎥")).toBeVisible();
  await expect(page.getByText("작은 글씨는 기준안 ‘대안 A’에 견준 차이입니다.")).toBeVisible();
  await expect(page.getByText("시뮬레이션 데이터").first()).toBeVisible();
  await expect(page.getByText("분석 ID E2E-0000000001")).toBeVisible();

  await button(page, "기준안으로: 대안 B").click();
  await expect(headers(page)).toHaveText(["항목", "대안 A", "대안 B기준안"]);
  await expect(region(page).getByText("−70,000㎥")).toBeVisible();

  await button(page, "지금 상태를 버전으로 남기기").click();
  await expect(page.getByText("‘버전 1’ 버전을 남겼습니다.")).toBeVisible();
  await setDepth(page, "대안 B", "7");
  await expect(headers(page)).toHaveText(["항목", "대안 A", "대안 B기준안고친 뒤 다시 분석하지 않음"]);
  await button(page, "보기: 버전 1").click();
  await expect(page.getByText("‘버전 1’ 버전을 보고 있습니다. 여기서는 고칠 수 없습니다.")).toBeVisible();
  await expect(region(page).getByText("100,000㎥")).toBeVisible();
  await expect(button(page, "고치기: 대안 B")).toHaveCount(0);
  await button(page, "되돌리기: 버전 1").click();
  await button(page, "되돌리기").click();
  await expect(headers(page)).toHaveText(["항목", "대안 A", "대안 B기준안"]);

  const [download] = await Promise.all([page.waitForEvent("download"), button(page, "파일로 내보내기").click()]);
  expect(download.suggestedFilename()).toMatch(/\.json$/);
  await page.locator('input[type="file"]').setInputFiles(await download.path());
  await expect(page.getByText("파일에서 ‘계획 1’ 계획을 불러왔습니다. 지금 대안은 다시 분석해 주세요.")).toBeVisible();
  const imported = ["항목", "대안 A아직 분석하지 않음", "대안 B기준안아직 분석하지 않음"];
  await expect(headers(page)).toHaveText(imported);
  await expect(page.getByText("파일에서 불러온 기록")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "계획", exact: true }).locator("option")).toHaveCount(2);

  // 새로 고치면 보던 계획이 그대로 열린다.
  await page.reload();
  await expect(headers(page)).toHaveText(imported);
  await expect(page.getByText("파일에서 불러온 기록")).toBeVisible();

  // 지도에 다녀와도 그대로다. 지도의 구역도 그대로다.
  await page.getByRole("link", { name: "지도로 돌아가기" }).click();
  await openZonePanel(page);
  await expect(zonePanel(page).getByText("구역 2").first()).toBeVisible();
  await zonePanel(page).getByRole("link", { name: "구역을 묶어 대안으로 비교하기" }).click();
  await expect(headers(page)).toHaveText(imported);
  expect(errors).toEqual({ pageErrors: [], consoleErrors: [] });
});

test("거절(422)은 그 대안에 적고, 요청이 많으면(429) 멈추고 다시 시도하게 하며, 분석을 그만둘 수 있다", async ({ page }) => {
  let mode: "reject" | "limit" | "hang" | "ok" = "reject";
  const requests = await serve(page, async (route, body) => {
    if (mode === "reject" && body.name === "대안 A") {
      const details = { zone_index: 1, reason: "시험용: 선이 서로 엇갈립니다." };
      const error = { code: "invalid_geometry", message: "시험용: 구역의 모양이 올바르지 않습니다.", details };
      return route.fulfill({ status: 422, json: { error } });
    }
    if (mode === "limit") {
      const error = { code: "rate_limited", message: "시험용: 요청이 많습니다.", details: null };
      return route.fulfill({ status: 429, json: { error } });
    }
    if (mode === "hang") return new Promise<void>(() => undefined);
    return answer(route, body);
  });
  await openWithZones(page);
  await createFirst(page);
  await button(page, "복제: 대안 A").click();
  await setDepth(page, "대안 B", "5");

  await button(page, "분석 (2개)").click();
  await expect(page.getByText("분석을 마쳤습니다. 분석하지 못한 대안이 1개 있습니다. 표에서 까닭을 확인하세요.")).toBeVisible();
  const failed = page.getByText("분석하지 못했습니다", { exact: true }).locator("..");
  await expect(failed).toContainText("구역: 구역 2");
  await expect(failed).toContainText("시험용: 구역의 모양이 올바르지 않습니다.");
  await expect(failed).toContainText("시험용: 선이 서로 엇갈립니다.");

  mode = "limit";
  await button(page, "분석 (1개)").click();
  const alert = page.getByRole("alert").filter({ hasText: "분석을 멈췄습니다." });
  await expect(alert).toContainText("시험용: 요청이 많습니다.");
  mode = "ok";
  await alert.getByRole("button", { name: "다시 시도" }).click();
  await expect(page.getByText("분석을 마쳤습니다.", { exact: true })).toBeVisible();
  await expect(button(page, "분석 (0개)")).toBeFocused();
  expect(requests.map((body) => body.name)).toEqual(["대안 A", "대안 B", "대안 A", "대안 A"]);

  mode = "hang";
  await setDepth(page, "대안 A", "4");
  await button(page, "분석 (1개)").click();
  await expect(page.getByText("대안 1개 가운데 1번째를 계산하고 있습니다.")).toBeVisible();
  await button(page, "그만두기").click();
  await expect(page.getByText("분석을 그만두었습니다.")).toBeVisible();
  await expect(button(page, "분석 (1개)")).toBeFocused();
  await expect(headers(page).nth(1)).toHaveText("대안 A기준안고친 뒤 다시 분석하지 않음");
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("저장이 막혀 있어도 대안을 만들고 분석할 수 있고, 파일로 남기라고 알린다", async ({ page }) => {
  await page.addInitScript(() => {
    for (const name of ["localStorage", "sessionStorage"]) {
      Object.defineProperty(window, name, {
        configurable: true,
        get: () => {
          throw new DOMException("blocked", "SecurityError");
        },
      });
    }
  });
  const errors = collectErrors(page);
  await serve(page);
  await page.goto("/");
  // 저장해 둔 언어도 읽지 못하므로 처음 언어(영어)로 연다. 한국어로 바꾼다.
  await page.getByRole("switch").click();
  await openZonePanel(page);
  await createZone(page, "129.2000", "35.8500");
  await zonePanel(page).getByRole("link", { name: "구역을 묶어 대안으로 비교하기" }).click();
  await createFirst(page, ["구역 1"]);
  await expect(page.getByText("이 브라우저에 저장하지 못했습니다. 파일로 내보내 두세요.")).toBeVisible();
  await analyze(page, 1);
  await expect(region(page).getByText("103,340㎡")).toBeVisible();
  expect(errors).toEqual({ pageErrors: [], consoleErrors: [] });
});

test("읽을 수 없는 파일은 까닭을 알리고, 저장해 둔 깨진 계획은 받거나 지울 수 있다", async ({ page }) => {
  await serve(page);
  await page.goto("/alternatives/");
  await page.evaluate(() => window.localStorage.setItem("chigis.plan.v1.p-broken", "{깨진 글"));
  await page.reload();
  await expect(page.getByText("읽지 못한 계획 1개")).toBeVisible();

  const choose = async (name: string, content: string) => {
    await page.locator('input[type="file"]').setInputFiles({ name, mimeType: "application/json", buffer: Buffer.from(content) });
  };
  // Next.js의 화면 알림도 alert 역할이라 글로 가린다.
  const alert = page.getByRole("alert").filter({ hasText: "불러" });
  // 앞의 "주의"는 알림 상자가 화면 낭독기에 읽어 주는 종류 표시다.
  const warned = (sentence: string) => `주의${sentence}`;
  await choose("a.json", "not json");
  await expect(alert).toHaveText(warned("읽을 수 있는 JSON 파일이 아니어서 불러오지 않았습니다."));
  await choose("b.json", '{"format":"other"}');
  await expect(alert).toHaveText(warned("CHIGIS 비교 계획 파일이 아니어서 불러오지 않았습니다."));
  await choose("c.json", '{"format":"chigis.plan","version":2}');
  await expect(alert).toHaveText(warned("더 새로운 형식의 파일이라 불러오지 못했습니다. 화면을 새로 고친 뒤 다시 해 보세요."));

  const [download] = await Promise.all([page.waitForEvent("download"), button(page, "파일로 받기: 읽지 못한 계획 1").click()]);
  expect(download.suggestedFilename()).toBe("chigis-plan-unreadable-1.json");
  await button(page, "지우기: 읽지 못한 계획 1").click();
  await button(page, "지우기").click();
  await expect(page.getByText("읽지 못한 계획 1개")).toHaveCount(0);
  await expect(button(page, "파일 불러오기")).toBeFocused();
  expect(await page.evaluate(() => window.localStorage.getItem("chigis.plan.v1.p-broken"))).toBeNull();
});

/** Tab(`backwards`면 Shift+Tab)으로 그 요소까지 간다. */
async function tabTo(page: Page, target: Locator, backwards = false): Promise<void> {
  for (let press = 0; press < 60; press += 1) {
    if (await target.evaluate((node) => node === document.activeElement)) return;
    await page.keyboard.press(backwards ? "Shift+Tab" : "Tab");
  }
  await expect(target).toBeFocused();
}

test("자판만으로 대안을 만들고 분석한다", async ({ page }) => {
  const requests = await serve(page);
  await openWithZones(page);
  for (const name of ["구역 1", "구역 2"]) {
    await tabTo(page, page.getByRole("checkbox", { name }));
    await page.keyboard.press("Space");
  }
  await tabTo(page, button(page, "첫 대안 만들기"));
  await page.keyboard.press("Enter");
  await expect(button(page, "지도에서 보기: 대안 A")).toBeFocused();

  await tabTo(page, button(page, "분석 (1개)"), true);
  await page.keyboard.press("Enter");
  await expect(page.getByText("분석을 마쳤습니다.")).toBeVisible();
  await expect(button(page, "분석 (0개)")).toBeFocused();
  expect(requests).toHaveLength(1);

  // 표의 영역은 자판으로 옮길 수 있다.
  await tabTo(page, region(page));
  await expect(region(page)).toBeFocused();
});

test("360px에서 두 언어 모두 가로로 넘치지 않고 대안 하나씩 본다", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await serve(page);
  await openWithZones(page, seededZones([LONG_NAME, "구역 2"]));
  await createFirst(page, [LONG_NAME, "구역 2"]);
  // 띄어쓰기 없는 긴 계획 이름과 대안 이름도 밀어내지 않는다.
  await page.getByLabel("계획 이름").fill(LONG_NAME);
  await button(page, "복제: 대안 A").click();
  await setDepth(page, "대안 B", "5");
  await analyze(page, 2);

  await expect(page.getByRole("table")).toHaveCount(0);
  await expect(page.getByRole("combobox", { name: "볼 대안" })).toHaveValue(/.+/);
  await expect(page.getByRole("heading", { level: 2, name: "위험도" })).toBeVisible();
  await expect(button(page, "고치기: 대안 A")).toHaveCount(0);
  expect(await overflow(page)).toBeLessThanOrEqual(0);

  await button(page, "고치기: 대안 B").click();
  await page.getByRole("dialog").getByLabel("대안 이름").fill(LONG_NAME);
  await page.getByRole("dialog").getByRole("button", { name: "닫기" }).click();
  expect(await overflow(page)).toBeLessThanOrEqual(0);

  await button(page, `고치기: ${LONG_NAME}`).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate((node) => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(0);
  expect(await dialog.boundingBox()).toMatchObject({ x: 0, y: 0, width: 360, height: 740 });
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();

  await page.getByRole("switch").click();
  await expect(page.getByRole("heading", { level: 1, name: "Compare alternatives" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Alternative to view" })).toBeVisible();
  expect(await overflow(page)).toBeLessThanOrEqual(0);
});

/** 대안 여섯 개를 만들어 분석한다. */
async function sixAnalyzed(page: Page): Promise<void> {
  await createFirst(page);
  for (const name of ["대안 A", "대안 B", "대안 C", "대안 D", "대안 E"]) await button(page, `복제: ${name}`).click();
  await expect(headers(page)).toHaveCount(7);
  // 결과까지 복제하지 않았으므로(분석 전) 여섯을 모두 보낸다.
  await analyze(page, 6);
}

test("대안이 여섯이면 표만 가로로 옮기고, 머리글과 첫 열은 남는다", async ({ page }) => {
  await page.setViewportSize({ width: 800, height: 800 });
  await serve(page);
  await openWithZones(page);
  await sixAnalyzed(page);
  await expect(button(page, "새 대안")).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByText("대안은 6개까지 만듭니다.")).toBeVisible();
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  expect(await region(page).evaluate((node) => node.scrollWidth > node.clientWidth)).toBe(true);

  await region(page).scrollIntoViewIfNeeded();
  const before = (await region(page).boundingBox())!;
  await region(page).evaluate((node) => node.scrollTo({ left: 400, top: 600 }));
  const header = (await headers(page).nth(1).boundingBox())!;
  const rowHeader = (await region(page).locator("tbody th[scope=row]").first().boundingBox())!;
  expect(header.y - before.y).toBeLessThanOrEqual(2);
  expect(rowHeader.x - before.x).toBeLessThanOrEqual(2);
});

test("인쇄하면 표와 글만 A4 가로로 나온다", async ({ page }) => {
  await serve(page);
  // 보고서 화면의 세로 용지 규칙이 남은 채 이 화면으로 와도 가로로 나와야 한다.
  await page.goto("/report/");
  await page.evaluate(
    (saved) => window.localStorage.setItem("chigis.zones.v1", JSON.stringify({ version: 1, zones: saved })),
    seededZones(),
  );
  await page.getByRole("link", { name: "지도로 돌아가기" }).click();
  await openZonePanel(page);
  await zonePanel(page).getByRole("link", { name: "구역을 묶어 대안으로 비교하기" }).click();
  await sixAnalyzed(page);
  await page.getByLabel("계획 이름").fill("시험 인쇄 계획");
  await page.getByLabel("메모").fill("시험용 메모");

  await page.emulateMedia({ media: "print" });
  // A4 가로에서 여백 12mm를 뺀 폭(273mm ≈ 1032px)에 여섯 열이 모두 담긴다.
  await page.setViewportSize({ width: 1032, height: 700 });
  expect(await region(page).evaluate((node) => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(0);
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  await expect(page.getByRole("paragraph").filter({ hasText: "시험 인쇄 계획" })).toBeVisible();
  await expect(page.getByRole("paragraph").filter({ hasText: "시험용 메모" })).toBeVisible();
  await expect(region(page).getByRole("table")).toBeVisible();
  await expect(page.getByRole("button").filter({ visible: true })).toHaveCount(0);
  // 열 이름은 글로 적는다(반복되는 머리글에서 단추의 글은 둘째 쪽부터 찍히지 않는다).
  const names = region(page).locator("thead [data-print-name]");
  await expect(names).toHaveCount(6);
  for (const [index, letter] of ["A", "B", "C", "D", "E", "F"].entries()) {
    await expect(names.nth(index)).toBeVisible();
    await expect(names.nth(index)).toHaveAttribute("data-print-name", `대안 ${letter}`);
  }
  await expect(canvas(page)).toBeHidden();
  await expect(page.getByRole("combobox").filter({ visible: true })).toHaveCount(0);
  await expect(page.getByRole("textbox").filter({ visible: true })).toHaveCount(0);

  // A4 가로(297×210mm)는 842×595pt다. 쪽마다 MediaBox가 하나씩 있다.
  const pdf = (await page.pdf({ preferCSSPageSize: true })).toString("latin1");
  const boxes = [...pdf.matchAll(/\/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)\s*\]/g)];
  expect(boxes.length).toBeGreaterThanOrEqual(1);
  for (const [, width, height] of boxes) {
    expect(Number(width)).toBeCloseTo(842, 0);
    expect(Number(height)).toBeCloseTo(595, 0);
  }
});

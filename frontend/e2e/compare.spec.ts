/**
 * 분석한 구역 나란히 보기.
 * 분석 정보, 지도 파일, 배경지도, 구역 분석은 모두 시험용 자료(data_status "simulated", 지어낸 유산 이름과 수치)다.
 * 좌표도 지어낸 곳이다.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";
import type { ZoneAnalysis, ZoneRequest } from "../src/lib/api";
import { makeZoneAnalysis } from "../src/test-utils/api-fixtures";
import { collectErrors, expectMapState, FIXTURE_META, serveAnalysisFixtures, useFakeBasemap } from "./helpers";

/** 구역 이름마다 정한 면적. 구역 2는 작아서 다른 구역과 10배 넘게 차이 난다. */
const AREAS: Readonly<Record<string, number>> = { "구역 1": 160_000, "구역 2": 8_100, "구역 3": 90_000 };
const LONG_NAME = "가".repeat(50);

/** 보낸 조건을 돌려주는 시험용 응답. 분석 ID를 시험용 분석 정보와 맞춰 "이전 분석" 안내가 나오지 않게 한다. */
function analysisFor({ name, buffer_m, conditions }: ZoneRequest): ZoneAnalysis {
  const { zone, impact, surroundings } = makeZoneAnalysis();
  return makeZoneAnalysis({
    analysis: FIXTURE_META.analysis,
    zone: { ...zone, name, area_m2: AREAS[name] ?? 90_000 },
    surroundings: { ...surroundings, buffer_m: buffer_m ?? 500 },
    impact: {
      ...impact,
      conditions: {
        development_type: conditions.development_type,
        building_area_m2: conditions.building_area_m2 ?? null,
        infrastructure_area_m2: conditions.infrastructure_area_m2 ?? null,
        floors_above: conditions.floors_above ?? null,
        floors_below: conditions.floors_below ?? null,
        excavation_depth_m: conditions.excavation_depth_m ?? null,
      },
    },
  });
}

test.beforeEach(async ({ page }) => {
  await useFakeBasemap(page);
});

async function openApp(page: Page): Promise<void> {
  await serveAnalysisFixtures(page, "ready");
  await page.route(
    (url) => url.pathname === "/api/v1/zones/analyze",
    (route) => route.fulfill({ json: analysisFor(route.request().postDataJSON() as ZoneRequest) }),
  );
  await page.goto("/");
  await expectMapState(page, "ready");
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await expect(zonePanel(page)).toBeVisible();
}

const zonePanel = (page: Page): Locator => page.getByRole("complementary", { name: "개발 구역" });
const compareButton = (page: Page): Locator => zonePanel(page).getByRole("button", { name: "구역 비교" });
const dialog = (page: Page): Locator => page.getByRole("dialog", { name: "구역 비교" });
const choice = (page: Page, name: string): Locator => dialog(page).getByRole("checkbox", { name });
const columnHeaders = (page: Page): Locator => dialog(page).getByRole("table").locator("thead th");

/** 좌표로 구역을 만들어 분석까지 한다. */
async function createAndAnalyze(page: Page, lon: string, lat: string, type = "housing"): Promise<void> {
  const panel = zonePanel(page);
  const toggle = panel.getByRole("button", { name: "좌표로 만들기" });
  if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
  await panel.getByLabel("중심 경도").fill(lon);
  await panel.getByLabel("중심 위도").fill(lat);
  await panel.getByLabel("가로(동서, m)").fill("300");
  await panel.getByLabel("세로(남북, m)").fill("300");
  await panel.getByRole("button", { name: "사각형 만들기" }).click();
  await panel.getByLabel("개발 유형").selectOption(type);
  await panel.getByRole("button", { name: /^분석/ }).click();
  await expect(panel.getByRole("region", { name: "분석 결과" })).toBeVisible();
}

/** 화면과 대화상자에서 가로로 넘친 px */
const overflow = async (page: Page): Promise<number[]> => [
  await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
  await dialog(page).evaluate((node) => node.scrollWidth - node.clientWidth),
];

test("구역 둘을 비교하고, 값이 바뀐 구역은 고를 수 없다", async ({ page }) => {
  const errors = collectErrors(page);
  await openApp(page);

  await createAndAnalyze(page, "129.2000", "35.8500");
  await expect(compareButton(page)).toBeDisabled();
  await expect(compareButton(page)).toHaveAccessibleDescription("분석한 구역이 둘 이상이면 비교할 수 있습니다");
  await createAndAnalyze(page, "129.2100", "35.8550", "road");
  await expect(compareButton(page)).toBeEnabled();

  await compareButton(page).click();
  await expect(dialog(page)).toBeVisible();
  await expect(dialog(page).getByRole("heading", { level: 2, name: "구역 비교" })).toBeFocused();
  await expect(columnHeaders(page)).toHaveText(["구역 1", "구역 2"]);
  const areaRow = dialog(page).getByRole("row").filter({ has: page.getByRole("rowheader", { name: "면적", exact: true }) });
  await expect(areaRow.getByRole("cell")).toHaveText(["160,000㎡", "8,100㎡"]);
  await expect(dialog(page).getByRole("note")).toHaveText([/개발 조건이 서로 다릅니다/, /면적이 크게 달라/]);
  await expect(dialog(page)).toContainText("시뮬레이션 데이터");
  await expect(dialog(page)).toContainText("어느 구역이 개발에 더 알맞다는 뜻이 아닙니다");
  await expect(dialog(page)).toContainText("분석 ID E2E-0000000001");
  // 대화상자가 열려 있으면 뒤의 도구 막대는 누를 수 없다(브라우저가 막는다).
  await expect(page.locator("dialog:modal")).toHaveCount(1);

  // Esc는 대화상자만 닫는다. 구역 패널은 열린 채이고 초점은 버튼으로 돌아온다.
  await page.keyboard.press("Escape");
  await expect(dialog(page)).toBeHidden();
  await expect(zonePanel(page)).toBeVisible();
  await expect(compareButton(page)).toBeFocused();

  // 둘째 구역의 조건을 바꾸면 분석한 구역이 하나뿐이라 버튼을 누를 수 없다.
  await zonePanel(page).getByLabel("개발 유형").selectOption("commercial");
  await expect(compareButton(page)).toBeDisabled();

  // 셋째 구역을 분석하면 다시 열 수 있고, 값이 바뀐 둘째는 이유와 함께 고를 수 없다.
  await createAndAnalyze(page, "129.2200", "35.8600");
  await compareButton(page).click();
  await expect(choice(page, "구역 2")).toBeDisabled();
  await expect(choice(page, "구역 2")).toHaveAccessibleDescription("값이 바뀌어 다시 분석해야 함");
  await expect(columnHeaders(page)).toHaveText(["구역 1", "구역 3"]);
  await choice(page, "구역 3").uncheck();
  await expect(dialog(page)).toContainText("비교할 구역을 하나 더 고르세요");
  await expect(dialog(page).getByRole("table")).toHaveCount(0);

  await dialog(page).getByRole("button", { name: "닫기" }).click();
  await expect(compareButton(page)).toBeFocused();
  expect(errors).toEqual({ pageErrors: [], consoleErrors: [] });
});

test("360px에서는 항목마다 값을 쌓고 넘치지 않는다", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await openApp(page);
  await createAndAnalyze(page, "129.2000", "35.8500");
  await createAndAnalyze(page, "129.2100", "35.8550");
  // 띄어쓰기 없는 긴 이름도 밀어내지 않는다.
  await zonePanel(page).getByRole("button", { name: "이름 바꾸기" }).click();
  await zonePanel(page).getByRole("textbox", { name: "구역 이름" }).fill(LONG_NAME);
  await zonePanel(page).getByRole("button", { name: "저장", exact: true }).click();

  await compareButton(page).click();

  await expect(dialog(page)).toBeVisible();
  await expect(dialog(page).getByRole("table")).toHaveCount(0);
  await expect(dialog(page).getByRole("heading", { level: 3, name: "위험도" })).toBeVisible();
  await expect(dialog(page).locator("dt").filter({ hasText: LONG_NAME }).first()).toBeAttached();
  expect(await overflow(page)).toEqual([0, 0]);
  await dialog(page).getByText(/^분석 ID/).scrollIntoViewIfNeeded();
  await expect(dialog(page).getByText(/^분석 ID/)).toBeInViewport();
  expect(await overflow(page)).toEqual([0, 0]);

  await page.keyboard.press("Escape");
  await expect(dialog(page)).toBeHidden();
  await expect(zonePanel(page)).toBeVisible();
  await expect(compareButton(page)).toBeFocused();
});

test("768px에서는 셋을 표로 넘치지 않게 보인다", async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 1024 });
  await openApp(page);
  await createAndAnalyze(page, "129.2000", "35.8500");
  await createAndAnalyze(page, "129.2100", "35.8550");
  await createAndAnalyze(page, "129.2200", "35.8600");
  await zonePanel(page).getByRole("button", { name: "이름 바꾸기" }).click();
  await zonePanel(page).getByRole("textbox", { name: "구역 이름" }).fill(LONG_NAME);
  await zonePanel(page).getByRole("button", { name: "저장", exact: true }).click();

  await compareButton(page).click();

  await expect(columnHeaders(page)).toHaveText(["구역 1", "구역 2", LONG_NAME]);
  expect(await overflow(page)).toEqual([0, 0]);
  // 표를 아래로 내려도 구역 이름은 대화상자 제목 아래에 남는다.
  await dialog(page).getByText(/^분석 ID/).scrollIntoViewIfNeeded();
  await expect(columnHeaders(page).first()).toBeInViewport();
  const headerTop = (await columnHeaders(page).first().boundingBox())!.y;
  const titleBottom = await dialog(page)
    .getByRole("heading", { level: 2 })
    .evaluate((node) => node.parentElement!.getBoundingClientRect().bottom);
  expect(Math.abs(headerTop - titleBottom)).toBeLessThanOrEqual(1);
});

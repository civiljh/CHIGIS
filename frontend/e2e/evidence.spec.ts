import { expect, test, type Locator, type Page } from "@playwright/test";
import config from "../playwright.config";
import type { CellDetail, Meta } from "../src/lib/api";
import { makeAddressSummary } from "../src/lib/info/testing";
import { makeCell, makeMeta } from "../src/test-utils/api-fixtures";
import {
  FIXTURE_CELLS,
  FIXTURE_META,
  canvas,
  centerOf,
  collectErrors,
  coordinateText,
  expectMapState,
  serveAnalysisFixtures,
  useFakeBasemap,
  type FixtureCell,
} from "./helpers";

// 점수의 근거와 검증 안내. 분석 결과가 아니라 시험용 자료(data_status "simulated")로 확인한다.

// Windows처럼 스크롤 막대가 자리를 차지해도 넘치지 않는지 보려고, 헤드리스의 스크롤 막대 숨김을 끈다.
test.use({ launchOptions: { ...config.use?.launchOptions, ignoreDefaultArgs: ["--hide-scrollbars"] } });

/** FE-002의 시험용 분석 정보에 검증 결과와 자료 출처를 덧씌운다. */
const META: Meta = { ...FIXTURE_META, validation: makeMeta().validation, sources: makeMeta().sources };

/** 격자마다 다른 값. 화면의 표고와 근접 거리로 어느 격자의 근거인지 알 수 있다. */
function valuesOf(cell: FixtureCell): { elevation: number; nearest: number } {
  const column = cell.e - 10000;
  const row = cell.n - 17000;
  return { elevation: 100 + 10 * column + row, nearest: 100 * (column + 1) + row };
}

/** 단위 시험의 격자 상세에 격자의 위치와 값을 덧씌운다. */
function detailOf(cell: FixtureCell): CellDetail {
  const { elevation, nearest } = valuesOf(cell);
  const [west, south, east, north] = cell.bounds;
  const base = makeCell();
  return makeCell({
    cell_id: cell.cell_id,
    analysis: META.analysis,
    center: centerOf(cell),
    polygon: { type: "Polygon", coordinates: [[[west, south], [east, south], [east, north], [west, north], [west, south]]] },
    types: base.types.map((type) => ({
      ...type,
      components: type.components.map((component) => {
        if (component.key === "proximity") return { ...component, nearest_site_m: nearest };
        if (component.key === "rule") {
          return {
            ...component,
            grades: component.grades.map((grade) => (grade.feature === "elevation_m" ? { ...grade, value: elevation } : grade)),
          };
        }
        return {
          ...component,
          factors: component.factors.map((factor) =>
            factor.feature === "elevation_m" ? { ...factor, value: elevation, range_min: 100, range_max: 250 } : factor,
          ),
        };
      }),
    })),
    terrain: base.terrain.map((item) => (item.key === "elevation_m" ? { ...item, value: elevation } : item)),
  });
}

async function serveEvidence(page: Page): Promise<void> {
  await serveAnalysisFixtures(page);
  // 나중에 등록한 응답이 먼저 답한다.
  await page.route((url) => url.pathname === "/api/v1/meta", (route) => route.fulfill({ json: META }));
  // 주소 자료는 없는 것으로 답해, "정보" 패널에서 세는 표가 늘지 않게 한다.
  await page.route(
    (url) => url.pathname === "/api/v1/addresses",
    (route) => route.fulfill({ json: { available: false, result: null } }),
  );
  await page.route(
    (url) => url.pathname === "/api/v1/cells/at",
    (route) => {
      const url = new URL(route.request().url());
      const lon = Number(url.searchParams.get("lon"));
      const lat = Number(url.searchParams.get("lat"));
      const cell = FIXTURE_CELLS.cells.find(
        ({ bounds: [west, south, east, north] }) => lon >= west && lon < east && lat >= south && lat < north,
      );
      // 수면이나 경계 밖의 답은 FE-002의 시험 자료에 맡긴다.
      return cell ? route.fulfill({ json: detailOf(cell) }) : route.fallback();
    },
  );
}

async function openMap(page: Page): Promise<void> {
  await page.goto("/");
  await expectMapState(page, "ready");
  // 분석 정보를 받으면 지도에 자료 상태가 붙는다.
  await expect(page.getByTestId("data-status")).toBeVisible();
}

const cellPanel = (page: Page) => page.getByRole("complementary", { name: "선택한 격자" });
const infoPanel = (page: Page) => page.getByRole("complementary", { name: "정보", exact: true });
const infoButton = (page: Page) => page.getByRole("button", { name: "정보", exact: true });

/** "정보" 패널의 접힌 묶음을 편다. */
async function openGroup(panel: Locator, name: string): Promise<void> {
  const group = panel.getByRole("button", { name, exact: true });
  await group.click();
  await expect(group).toHaveAttribute("aria-expanded", "true");
}
const scroller = (panel: Locator) => panel.locator(":scope > div.overflow-y-auto");
const content = (panel: Locator, section: string) => panel.locator(`#evidence-${section}-content`);
const cellIdLabel = (panel: Locator) => panel.getByText(/^100m_E\d+_N\d+$/);

/** 패널에 보이는 격자 ID의 시험용 격자. `not`을 주면 그 격자가 아닌 것이 보일 때까지 기다린다. */
async function shownCell(panel: Locator, not?: FixtureCell): Promise<FixtureCell> {
  const label = not ? cellIdLabel(panel).filter({ hasNotText: not.cell_id }) : cellIdLabel(panel);
  await expect(label).toBeVisible();
  const id = await label.innerText();
  const cell = FIXTURE_CELLS.cells.find((item) => item.cell_id === id);
  if (!cell) throw new Error(`시험용 격자가 아닙니다: ${id}`);
  return cell;
}

async function clickMap(page: Page, offsetX = 0): Promise<void> {
  const box = (await canvas(page).boundingBox())!;
  await page.mouse.click(box.x + box.width / 2 + offsetX, box.y + box.height / 2);
}

async function tabTo(page: Page, target: Locator, key: "Tab" | "Shift+Tab" = "Tab"): Promise<void> {
  for (let i = 0; i < 40; i += 1) {
    await page.keyboard.press(key);
    if (await target.evaluate((element) => element === document.activeElement)) return;
  }
  throw new Error(`${key}으로 닿지 않습니다.`);
}

/** 지도가 다 움직여 중심 좌표가 더 바뀌지 않을 때까지 기다린다. */
async function settled(page: Page): Promise<void> {
  let previous = "";
  await expect
    .poll(
      async () => {
        const current = await coordinateText(page).innerText();
        const same = current === previous;
        previous = current;
        return same;
      },
      { intervals: [400] },
    )
    .toBe(true);
}

/** 보이는 제목의 단계를 문서 순서대로 */
async function headingLevels(panel: Locator): Promise<number[]> {
  return panel
    .locator("h1, h2, h3, h4, h5, h6")
    .evaluateAll((nodes) => nodes.filter((node) => !node.closest("[hidden]")).map((node) => Number(node.tagName.slice(1))));
}

/** 패널 안에서 가로로 넘치는 것과 세로 스크롤 막대의 폭 */
async function layout(panel: Locator): Promise<{ scrollbar: number; scroll: number; outside: string[]; page: number }> {
  return scroller(panel).evaluate((area: HTMLElement) => {
    const limit = area.getBoundingClientRect().left + area.clientWidth;
    const outside = [...area.querySelectorAll<HTMLElement>("*")]
      .filter((node) => !node.closest(".sr-only") && node.getClientRects().length > 0)
      .filter((node) => node.getBoundingClientRect().right > limit + 0.5)
      .map((node) => `${node.tagName} ${node.textContent?.slice(0, 30)}`);
    const root = document.documentElement;
    return {
      scrollbar: area.offsetWidth - area.clientWidth,
      scroll: area.scrollWidth - area.clientWidth,
      outside,
      page: root.scrollWidth - root.clientWidth,
    };
  });
}

async function expectNoOverflow(panel: Locator): Promise<void> {
  const { scrollbar, ...overflow } = await layout(panel);
  expect(scrollbar, "스크롤 막대가 자리를 차지해야 좁은 폭의 확인이 뜻이 있다").toBeGreaterThan(0);
  expect(overflow).toEqual({ scroll: 0, outside: [], page: 0 });
}

test.describe("점수의 근거", () => {
  test.beforeEach(async ({ page }) => {
    await useFakeBasemap(page);
    await serveEvidence(page);
  });

  test("1. 격자를 골라 근거를 펼치고 다른 격자를 고르면, 내용은 바뀌고 펼침은 남는다", async ({ page }) => {
    const errors = collectErrors(page);
    await openMap(page);

    await clickMap(page);
    const panel = cellPanel(page);
    const first = await shownCell(panel);
    await expect(panel.getByRole("heading", { level: 3, name: "점수의 근거" })).toBeVisible();
    await expect(panel.getByRole("list", { name: "유산 유형별 점수" }).getByRole("listitem")).toHaveCount(4);

    const living = panel.getByRole("button", { name: "생활·생산·기타 근거 보기" });
    const livingContent = panel.locator("#evidence-type-living-content");
    await living.click();
    await expect(livingContent).toContainText(`같은 유형에서 가장 가까운 유산까지 ${valuesOf(first).nearest}m`);
    await panel.getByRole("button", { name: /^지형 값/ }).click();
    await expect(content(panel, "terrain")).toContainText(`${valuesOf(first).elevation}m`);
    await panel.getByRole("button", { name: /^한계와 출처/ }).click();
    await expect(content(panel, "sources")).toContainText("수집 2026. 12. 20.");

    const levels = await headingLevels(panel);
    expect(levels[0]).toBe(2);
    expect(Math.max(...levels)).toBe(5);
    levels.reduce((previous, level) => {
      expect(level).toBeLessThanOrEqual(previous + 1);
      return level;
    });

    // 근거의 끝까지 내려간 상태에서 다른 격자를 고른다.
    await scroller(panel).evaluate((area) => (area.scrollTop = area.scrollHeight));
    expect(await scroller(panel).evaluate((area) => area.scrollTop)).toBeGreaterThan(0);
    await clickMap(page, -150);
    const second = await shownCell(panel, first);

    // 새 격자는 요약(맨 위)부터 보인다.
    await expect(scroller(panel)).toHaveJSProperty("scrollTop", 0);
    await expect(living).toHaveAttribute("aria-expanded", "true");
    await expect(panel.getByRole("button", { name: /^지형 값/ })).toHaveAttribute("aria-expanded", "true");
    await expect(content(panel, "terrain")).toContainText(`${valuesOf(second).elevation}m`);
    await expect(content(panel, "terrain")).not.toContainText(`${valuesOf(first).elevation}m`);
    await expect(livingContent).toContainText(`같은 유형에서 가장 가까운 유산까지 ${valuesOf(second).nearest}m`);
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("2. 키보드만으로 격자를 고르고, 복사하고, 근거를 펼치고, 옆 격자로 옮긴다", async ({ page, context }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    const errors = collectErrors(page);
    await openMap(page);

    await tabTo(page, canvas(page));
    await page.keyboard.press("Enter");
    const panel = cellPanel(page);
    const first = await shownCell(panel);

    await tabTo(page, panel.getByRole("button", { name: "격자 ID 복사" }));
    await page.keyboard.press("Enter");
    await expect(panel.getByRole("status")).toHaveText("격자 ID를 복사했습니다.");
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(first.cell_id);

    const living = panel.getByRole("button", { name: "생활·생산·기타 근거 보기" });
    await tabTo(page, living);
    await page.keyboard.press("Space");
    await expect(living).toHaveAttribute("aria-expanded", "true");
    for (const [name, section] of [
      [/^신뢰도에서 감점된 이유/, "confidence"],
      [/^지형 값/, "terrain"],
      [/^계산에 쓰지 못한 자료/, "missing"],
      [/^한계와 출처/, "sources"],
    ] as const) {
      await tabTo(page, panel.getByRole("button", { name }));
      await page.keyboard.press("Enter");
      await expect(content(panel, section)).toBeVisible();
    }
    // 마지막 항목은 다시 접을 수 있다.
    await page.keyboard.press("Enter");
    await expect(content(panel, "sources")).toBeHidden();
    await expect(content(panel, "terrain")).toContainText(`${valuesOf(first).elevation}m`);

    // 지도로 돌아가 왼쪽으로 옮긴 뒤 가운데 격자를 고른다.
    await tabTo(page, canvas(page), "Shift+Tab");
    await page.keyboard.press("ArrowLeft");
    await settled(page);
    await page.keyboard.press("Enter");
    const second = await shownCell(panel, first);

    await expect(living).toHaveAttribute("aria-expanded", "true");
    await expect(content(panel, "terrain")).toContainText(`${valuesOf(second).elevation}m`);
    await expect(content(panel, "sources")).toBeHidden();
    await expect(panel.getByRole("status")).toBeEmpty();
    expect(errors.consoleErrors).toEqual([]);
  });

  test("3. 정보 패널의 '한계점'에 검증 방법과 표, 범위가 있다", async ({ page }) => {
    await openMap(page);
    const panel = infoPanel(page);
    if (await panel.isHidden()) await infoButton(page).click();
    await openGroup(panel, "한계점");

    await expect(panel.getByRole("heading", { level: 4, name: "얼마나 맞는지 확인한 방법" })).toBeVisible();
    await expect(panel).toContainText("유산 138건을 유산이 있는 블록 10곳으로 나눠 확인했습니다.");
    const table = panel.getByRole("table", { name: /숨긴 유산이 들어온 비율/ });
    await expect(table.getByRole("rowheader")).toHaveText(["5%", "15%", "35%", "65%"]);
    const fifteen = table.getByRole("row").filter({ has: page.getByRole("rowheader", { name: "15%" }) });
    await expect(fifteen).toContainText("50.0%");
    await expect(fifteen).toContainText("40.0–60.0%");
    const far = panel.getByRole("table", { name: /알려진 유산이 가까이 없을 때/ });
    await expect(far.getByRole("rowheader")).toHaveText(["1km", "2km", "3km", "5km"]);
  });

  test("4. 360px 폭의 겹쳐 뜨는 패널에서도 근거와 검증 표가 넘치지 않는다", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    await openMap(page);
    await clickMap(page);
    const panel = cellPanel(page);
    await shownCell(panel);
    for (const name of [/^신뢰도에서/, /^지형 값/, /^계산에 쓰지/, /^한계와 출처/]) {
      await panel.getByRole("button", { name }).click();
    }
    for (const name of ["생활·생산·기타", "불교유산", "성곽·관아", "고분·묘"]) {
      await panel.getByRole("button", { name: `${name} 근거 보기` }).click();
    }
    await expectNoOverflow(panel);

    await panel.getByRole("button", { name: "닫기" }).click();
    await infoButton(page).click();
    const info = infoPanel(page);
    await openGroup(info, "한계점");
    await expect(info.getByRole("table")).toHaveCount(2);
    for (const name of ["유의사항", "지도 정보", "자료 출처"]) await openGroup(info, name);
    await expectNoOverflow(info);
  });

  test("5. 복사하지 못하면 알린다", async ({ page }) => {
    await page.addInitScript(() => {
      navigator.clipboard.writeText = () => Promise.reject(new Error("denied"));
    });
    await openMap(page);
    await clickMap(page);
    const panel = cellPanel(page);
    await shownCell(panel);

    await panel.getByRole("button", { name: "격자 ID 복사" }).click();

    await expect(panel.getByRole("status")).toHaveText(/격자 ID를 복사하지 못했습니다\./);
  });

  test("6. 정보의 모델 비교를 펼치면 표 두 개가 보이고 360px에서 넘치지 않는다", async ({ page }) => {
    const errors = collectErrors(page);
    // 공용 시험 자료는 비교가 없는 분석이라 이 시험에서만 이 항목을 바꾼다. 나중에 등록한 응답이 먼저 답한다.
    const meta: Meta = { ...META, model_comparison: makeMeta().model_comparison };
    await page.route((url) => url.pathname === "/api/v1/meta", (route) => route.fulfill({ json: meta }));
    await page.setViewportSize({ width: 360, height: 800 });
    await openMap(page);
    await infoButton(page).click();
    const info = infoPanel(page);
    await openGroup(info, "한계점");
    const toggle = info.getByRole("button", { name: /기계학습 모델로 바꿔 본 결과/ });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await expect(info.getByRole("table")).toHaveCount(2);

    await toggle.click();

    await expect(info).toContainText("지금 보이는 위험도에는 이 모델들을 쓰지 않았습니다.");
    await expect(info.getByRole("table")).toHaveCount(4);
    for (const area of ["15%", "65%"]) {
      const table = info.getByRole("table", { name: `상위 ${area} 면적에 들어온 유산의 비율`, exact: true });
      await expect(table.getByRole("rowheader")).toHaveText([
        "지금 방식(구간별 비율)",
        "랜덤 포레스트",
        "XGBoost",
        "두 모델의 평균",
      ]);
    }
    await expect(info).toContainText("−20.0~−5.0%p");
    await expectNoOverflow(info);
    // 표의 칸 밖으로 글자가 넘쳐 옆 칸과 겹치지 않는다.
    const spilled = await info
      .locator("table th, table td")
      .evaluateAll((cells) => cells.filter((cell) => cell.scrollWidth > cell.clientWidth).map((cell) => cell.textContent));
    expect(spilled).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("7. 주소 자료의 표와 자료 이름이 있어도 360px에서 넘치지 않는다", async ({ page }) => {
    const errors = collectErrors(page);
    await page.route(
      (url) => url.pathname === "/api/v1/addresses",
      (route) => route.fulfill({ json: { available: true, result: makeAddressSummary() } }),
    );
    await page.setViewportSize({ width: 360, height: 800 });
    await openMap(page);
    await infoButton(page).click();
    const info = infoPanel(page);
    for (const name of ["한계점", "자료 출처"]) await openGroup(info, name);

    await expect(info.getByRole("table", { name: "거리마다 확인한 시험 결과" })).toBeVisible();
    await expect(info.getByRole("table", { name: /자리를 찾은 근거/ })).toBeVisible();
    await expect(info.getByRole("list", { name: "주소 찾기에 쓴 자료" })).toBeVisible();
    await expectNoOverflow(info);
    const spilled = await info
      .locator("table th, table td")
      .evaluateAll((cells) => cells.filter((cell) => cell.scrollWidth > cell.clientWidth).map((cell) => cell.textContent));
    expect(spilled).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });
});

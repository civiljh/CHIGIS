/**
 * CHIGIS 안의 화면은 같은 창에서 연다. 지도로 돌아오면(링크, 뒤로 가기) 보던 그대로이고, 새로 고치면 처음 값이다.
 * 응답은 모두 시험용 자료다(지어낸 주소·좌표·수치). 실제 분석이나 실제 주소가 아니다.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";
import { makeMatch, makeResponse } from "../src/lib/address/testing";
import { makeGraphResult } from "../src/lib/graph/testing";
import { makeHistoryMap } from "../src/lib/histmap/testing";
import { makeZoneAnalysis } from "../src/test-utils/api-fixtures";
import {
  canvas,
  centerOf,
  collectErrors,
  coordinateText,
  expectMapState,
  fixtureCell,
  mapContainer,
  serveAnalysisFixtures,
  settledScale,
  useFakeBasemap,
} from "./helpers";
import { fakeHistoryArchive } from "./history-tiles";

const CELL = fixtureCell(2, 4);
const HERE = centerOf(CELL);
const MATCH = makeMatch("shops", {
  place: {
    ...makeMatch("shops").place,
    ...HERE,
    bounds: [HERE.lon - 0.002, HERE.lat - 0.0015, HERE.lon + 0.002, HERE.lat + 0.0015],
  },
});
const HISTORY = makeHistoryMap();

test.beforeEach(async ({ page }) => {
  await useFakeBasemap(page);
});

async function serve(page: Page, graph: "missing" | "available" = "missing"): Promise<void> {
  await serveAnalysisFixtures(page);
  const json = (pathname: string, body: unknown) =>
    page.route(
      (url) => url.pathname === pathname,
      (route) => route.fulfill({ json: body }),
    );
  await json("/api/v1/features", { georef: "available", graph, oldmap: "available", embedding: "missing" });
  await json("/api/v1/graph", { available: true, result: makeGraphResult() });
  await json("/api/v1/history-map", { available: true, map: HISTORY });
  await json("/api/v1/georef", { available: false, result: null });
  await json("/api/v1/oldmap", { available: false, result: null });
  await json("/api/v1/addresses/search", makeResponse({ matches: [MATCH] }));
  await json("/api/v1/zones/analyze", makeZoneAnalysis());
  const archive = fakeHistoryArchive("#8a5a2b", HISTORY.tiles.bounds);
  await page.route(
    (url) => url.pathname === "/tiles/history.pmtiles",
    (route) => {
      const range = /^bytes=(\d+)-(\d+)$/.exec(route.request().headers()["range"] ?? "");
      if (!range) return route.fulfill({ status: 200, body: archive });
      const start = Number(range[1]);
      const end = Math.min(Number(range[2]), archive.length - 1);
      const headers = { "Content-Range": `bytes ${start}-${end}/${archive.length}`, "Accept-Ranges": "bytes" };
      return route.fulfill({ status: 206, body: archive.subarray(start, end + 1), headers });
    },
  );
}

async function openMap(page: Page, graph: "missing" | "available" = "missing"): Promise<void> {
  await serve(page, graph);
  await page.goto("/");
  await expectMapState(page, "ready");
  // 문서를 다시 받으면 사라지는 표식. 화면 이동이 같은 문서 안에서 일어나는지 본다.
  await page.evaluate(() => ((window as unknown as { kept: boolean }).kept = true));
}

const kept = (page: Page) => page.evaluate(() => (window as unknown as { kept?: boolean }).kept === true);

const panel = (page: Page, name: string): Locator => page.getByRole("complementary", { name, exact: true });
const layers = (page: Page) => panel(page, "레이어");
const zonePanel = (page: Page) => panel(page, "개발 구역");
const cellPanel = (page: Page) => panel(page, "선택한 격자");
const bar = (page: Page) => page.getByRole("region", { name: "그리기 안내" });
const card = (page: Page) => page.getByTestId("map-address-search").getByRole("region", { name: "고른 주소" });
/** 패널에 적힌 격자 ID */
const cellId = (page: Page) => page.locator("#panel-cell dd .break-all");
const historyBox = (page: Page) => layers(page).getByRole("checkbox", { name: /지형도/ });
const opacity = (page: Page) => layers(page).getByRole("slider", { name: "과거 지도 불투명도" });
const OLDMAP = "옛 지도에서 읽은 땅 쓰임";
const GEOREF = "다른 맞춤 방법과 비교 (시험판)";

/** 패널의 스크롤 자리 */
const scrollOf = (target: Locator) => target.locator(":scope > div").nth(1).evaluate((element) => element.scrollTop);

/** 지도 칸과 그림판의 크기가 맞고 움직임이 끝날 때까지 */
async function settled(page: Page): Promise<{ scale: number; center: string }> {
  await expectMapState(page, "ready");
  await expect
    .poll(async () => {
      const [outer, inner] = await Promise.all([mapContainer(page).boundingBox(), canvas(page).boundingBox()]);
      return outer && inner ? Math.abs(outer.width - inner.width) + Math.abs(outer.height - inner.height) : -1;
    })
    .toBeLessThanOrEqual(1);
  // 마우스가 지도 밖이면 상태 표시줄이 중심 좌표를 보인다.
  await page.mouse.move(1, 1);
  const scale = await settledScale(page);
  return { scale, center: await coordinateText(page).innerText() };
}

/** 다른 화면으로 가서 그 화면의 제목과 맨 위를 확인한다. */
async function leave(page: Page, link: string): Promise<void> {
  await layers(page).getByRole("link", { name: link }).click();
  const title = link === OLDMAP ? OLDMAP : "옛 지도 위치 맞춤 (시험판)";
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
  await expect(page).toHaveURL(link === OLDMAP ? /\/oldmap\/$/ : /\/georef\/$/);
  await expect(page).toHaveTitle(`${title} · CHIGIS`);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  await expect(canvas(page)).toHaveCount(0);
  expect(page.context().pages()).toHaveLength(1);
  expect(await kept(page)).toBe(true);
}

test("지도 → 안의 화면 → 지도(링크, 뒤로 가기): 창이 늘지 않고 보던 그대로다", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = collectErrors(page);
  await openMap(page);
  const atStart = await settled(page);

  // 주소로 찾는다(지도가 그 범위로 가고 그 자리의 격자를 고른다). 그 뒤 손으로 다른 곳을 본다.
  const search = page.getByTestId("map-address-search").getByRole("textbox", { name: "주소로 찾기" });
  await search.fill("시험로 14-2");
  await search.press("Enter");
  await expect(card(page)).toBeVisible();
  await expect(cellPanel(page)).toContainText(CELL.cell_id);
  await settled(page);
  await page.getByRole("button", { name: "축소", exact: true }).click();
  await settled(page);
  const box = (await canvas(page).boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 - 150, box.y + box.height / 2 + 90, { steps: 8 });
  await page.waitForTimeout(300);
  await page.mouse.up();

  await layers(page).getByRole("radio", { name: "데이터 신뢰도" }).check();
  await layers(page).getByRole("checkbox", { name: /보호구역/ }).check();
  await historyBox(page).check();
  await opacity(page).fill("40");

  // 개발 구역을 만들고 분석한다.
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await zonePanel(page).getByRole("button", { name: "주소나 좌표로 만들기" }).click();
  await zonePanel(page).getByLabel("중심 경도").fill(HERE.lon.toFixed(6));
  await zonePanel(page).getByLabel("중심 위도").fill(HERE.lat.toFixed(6));
  await zonePanel(page).getByLabel("가로(동서, m)").fill("300");
  await zonePanel(page).getByLabel("세로(남북, m)").fill("200");
  await zonePanel(page).getByRole("button", { name: "사각형 만들기" }).click();
  await zonePanel(page).getByLabel("개발 유형").selectOption("housing");
  await zonePanel(page).getByLabel("건축면적(㎡)").fill("1234");
  await zonePanel(page).getByRole("button", { name: /^분석/ }).click();
  const result = page.getByRole("region", { name: "분석 결과" });
  await expect(result).toContainText("시험용 권고 문장입니다.");

  await historyBox(page).scrollIntoViewIfNeeded();
  await layers(page).getByRole("link", { name: OLDMAP }).scrollIntoViewIfNeeded();
  const scrolled = await scrollOf(layers(page));
  const seen = await settled(page);
  expect(seen).not.toEqual(atStart);

  async function expectAsBefore(): Promise<void> {
    await expect(page).toHaveTitle("CHIGIS · 경주시 문화유산 사전 검토");
    expect(await settled(page)).toEqual(seen);
    await expect(layers(page).getByRole("radio", { name: "데이터 신뢰도" })).toBeChecked();
    await expect(layers(page).getByRole("checkbox", { name: /보호구역/ })).toBeChecked();
    await expect(historyBox(page)).toBeChecked();
    await expect(opacity(page)).toHaveValue("40");
    expect(await scrollOf(layers(page))).toBe(scrolled);
    await expect(card(page).getByRole("heading", { name: "시험로 14-2" })).toBeVisible();
    await expect(canvas(page)).toHaveCount(1);
    expect(page.context().pages()).toHaveLength(1);
    expect(await kept(page)).toBe(true);
  }

  // 1. 링크로 돌아온다. 구역 패널과 결과, 적은 조건이 그대로다.
  await leave(page, OLDMAP);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "지도로 돌아가기" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expectAsBefore();
  await expect(zonePanel(page)).toBeVisible();
  await expect(result).toContainText("시험용 권고 문장입니다.");
  await expect(zonePanel(page).getByLabel("건축면적(㎡)")).toHaveValue("1234");

  // 2. 브라우저의 뒤로 가기. 고른 격자의 패널을 연 채로 다녀온다.
  await zonePanel(page).getByRole("button", { name: "닫기" }).click();
  await settled(page);
  await canvas(page).focus();
  await page.keyboard.press("Enter");
  await expect(cellPanel(page)).toContainText("격자 ID");
  const picked = await cellId(page).innerText();
  const withCell = await settled(page);
  await leave(page, GEOREF);
  await page.goBack();
  await expect(page).toHaveURL((url) => url.pathname === "/");
  expect(await settled(page)).toEqual(withCell);
  await expect(cellId(page)).toHaveText(picked);
  await expect(historyBox(page)).toBeChecked();
  await expect(opacity(page)).toHaveValue("40");
  await expect(card(page)).toBeVisible();
  expect(await kept(page)).toBe(true);

  // 3. 다른 화면에서 바꾼 언어가 지도에도 이어진다.
  await leave(page, OLDMAP);
  await page.getByRole("switch").click();
  await page.getByRole("link", { name: "Back to the map" }).click();
  await expect(page.getByRole("complementary", { name: "Layers", exact: true })).toBeVisible();
  await expect(cellId(page)).toHaveText(picked);
  await page.getByRole("switch").click();

  // 새로 고치면 처음 값이다. 지도 위치는 저장하지 않는다.
  await page.reload();
  await expectMapState(page, "ready");
  const again = await settled(page);
  expect(again).toEqual(atStart);
  await expect(layers(page).getByRole("radio", { name: "종합 위험도" })).toBeChecked();
  await expect(historyBox(page)).not.toBeChecked();
  await expect(card(page)).toHaveCount(0);
  const storage = await page.evaluate(() => JSON.stringify(window.localStorage));
  expect(storage).not.toContain("zoom");

  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

test("구역을 그리다가 다녀오면 같은 도구로 이어지고, 찍던 점이 지워진 것을 알린다", async ({ page }) => {
  test.setTimeout(90_000);
  const errors = collectErrors(page);
  await openMap(page);
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await zonePanel(page).getByRole("button", { name: "다각형 그리기" }).click();
  await expect(bar(page)).toContainText("지도를 눌러 꼭짓점을 찍으세요");
  await settled(page);

  const click = async (dx: number, dy: number) => {
    const box = (await canvas(page).boundingBox())!;
    await page.mouse.click(box.x + box.width / 2 + dx, box.y + box.height / 2 + dy);
    await page.waitForTimeout(150);
  };
  await click(-60, -40);
  await click(20, -40);

  await leave(page, OLDMAP);
  await page.goBack();
  await expectMapState(page, "ready");

  await expect(bar(page)).toContainText("지도를 눌러 꼭짓점을 찍으세요");
  await expect(bar(page)).toContainText("다른 화면에 다녀오면서 그리던 점이 지워졌습니다");
  await expect(zonePanel(page)).toContainText("아직 만든 구역이 없습니다");
  await settled(page);
  // 그리는 동안의 누름은 격자를 고르지 않는다.
  await click(-60, -40);
  await click(20, -40);
  await click(20, 40);
  await page.getByRole("button", { name: "그리기 완료" }).click();
  await expect(zonePanel(page).getByRole("button", { name: "구역 1", exact: true })).toBeVisible();
  await expect(cellPanel(page)).toBeHidden();

  // 모양을 고치는 중에도 이어진다.
  await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
  await expect(bar(page)).toContainText("꼭짓점을 끌어 옮기고");
  await settled(page);
  /** 저장해 둔 구역의 첫 꼭짓점 */
  const firstPoint = () =>
    page.evaluate(() => {
      const saved = Object.values(window.localStorage).find((value) => value.includes('"Polygon"'))!;
      return /"coordinates":\[\[\[([\d.]+),([\d.]+)\]/.exec(saved)!.slice(1).map(Number);
    });
  const before = await firstPoint();
  // 안쪽을 끌면 통째로 옮겨진다. 저장은 "편집 완료"를 눌러야 한다.
  const box = (await canvas(page).boundingBox())!;
  const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
  await page.mouse.move(x - 7, y - 13);
  await page.mouse.down();
  await page.mouse.move(x + 73, y + 47, { steps: 8 });
  await page.mouse.up();
  await page.waitForTimeout(300);
  expect(await firstPoint()).toEqual(before);
  await leave(page, GEOREF);
  await page.getByRole("link", { name: "지도로 돌아가기" }).click();
  await expectMapState(page, "ready");
  await expect(bar(page)).toContainText("꼭짓점을 끌어 옮기고");
  await settled(page);
  await page.getByRole("button", { name: "편집 완료" }).click();
  await expect(bar(page)).toBeHidden();
  // 다녀오기 전에 옮긴 모양이 저장된다(동쪽·남쪽으로).
  const after = await firstPoint();
  expect(after[0]).toBeGreaterThan(before[0]!);
  expect(after[1]).toBeLessThan(before[1]!);

  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

test("격자의 '관계 찾아보기'는 같은 창에서 그 유산을 열고, 뒤로 가면 격자 패널이 그대로다", async ({ page }) => {
  const errors = collectErrors(page);
  await openMap(page, "available");
  const search = page.getByTestId("map-address-search").getByRole("textbox", { name: "주소로 찾기" });
  await search.fill("시험로 14-2");
  await search.press("Enter");

  await cellPanel(page).getByRole("link", { name: "시험용 유산 1 관계 찾아보기" }).click();

  await expect(page).toHaveURL(/\/graph\/#id=00000000000000001$/);
  await expect(page).toHaveTitle("유산의 관계 찾아보기 · CHIGIS");
  await expect(page.getByRole("heading", { level: 2, name: "유산 시험용 가온사 삼층석탑" })).toBeVisible();
  expect(page.context().pages()).toHaveLength(1);
  await page.goBack();
  await expect(cellId(page)).toHaveText(CELL.cell_id);
  expect(await kept(page)).toBe(true);
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

test("정보 패널의 안쪽 링크는 모두 같은 창에서 열리고, 뒤로 가면 펼친 묶음이 그대로다", async ({ page }) => {
  const errors = collectErrors(page);
  await openMap(page, "available");
  await page.getByRole("banner").getByRole("button", { name: "정보", exact: true }).click();
  const info = panel(page, "정보");
  for (const group of ["한계점", "자료 출처"]) await info.getByRole("button", { name: group, exact: true }).click();
  const links = info.locator('a[href^="/"]');
  // 안내의 다섯(대안 비교, 관계, 땅 쓰임, 위치 맞춤, 자료 품질)과 한계점, 자료 출처의 자료 품질
  await expect(links).toHaveCount(7);
  const hrefs = await links.evaluateAll((items) => items.map((item) => item.getAttribute("href")!));

  for (const [index, href] of hrefs.entries()) {
    await links.nth(index).click();
    await expect(page).toHaveURL(new RegExp(`${href}$`));
    await expect(page.getByRole("link", { name: "지도로 돌아가기" })).toBeVisible();
    expect(page.context().pages()).toHaveLength(1);
    await page.goBack();
    await expect(links).toHaveCount(7);
    await expect(info.getByRole("button", { name: "한계점", exact: true })).toHaveAttribute("aria-expanded", "true");
  }

  expect(await kept(page)).toBe(true);
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

// ── "다른 화면" 메뉴 ──────────────────────────────────────────────

const GRAPH = "유산의 관계 찾아보기";
const QUALITY = "자료 품질과 이용 조건";

const menuButton = (page: Page, name = "다른 화면") => page.getByRole("button", { name, exact: true });
const menu = (page: Page, name = "다른 화면") => page.getByRole("navigation", { name, exact: true });
const menuLink = (page: Page, name: string) => menu(page).getByRole("link", { name, exact: true });
const backLink = (page: Page) => page.getByRole("link", { name: "지도로 돌아가기", exact: true });

/** 메뉴를 열어 그 화면으로 간다. */
async function goByMenu(page: Page, name: string, path: RegExp): Promise<void> {
  await menuButton(page).click();
  await menuLink(page, name).click();
  await expect(page).toHaveURL(path);
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(menu(page)).toBeHidden();
}

/**
 * 머리글의 글자와 단추 가운데 서로 겹치거나 화면 밖으로 나가거나 두 줄이 된 것. 메뉴 목록 안은 보지 않는다.
 * 상표의 글은 넘치면 제 칸 밖으로 나가므로 글자 상자로 본다.
 */
function headerProblems(header: Locator): Promise<string[]> {
  return header.evaluate((element) => {
    const width = document.documentElement.clientWidth;
    const items = [...element.querySelectorAll<HTMLElement>("h1 > span, a, button")]
      .filter((item) => !item.closest("nav") && item.getClientRects().length > 0)
      .map((item) => ({ name: item.textContent?.trim() || item.getAttribute("aria-label")!, box: item.getBoundingClientRect() }))
      .sort((a, b) => a.box.left - b.box.left);
    const problems = items.filter(({ box }) => box.left < 0 || box.right > width + 0.5).map(({ name }) => `화면 밖: ${name}`);
    for (const [index, { name, box }] of items.entries()) {
      for (const other of items.slice(index + 1)) {
        if (other.box.left < box.right - 0.5 && other.box.top < box.bottom - 0.5 && box.top < other.box.bottom - 0.5) {
          problems.push(`겹침: ${name} / ${other.name}`);
        }
      }
    }
    const middles = items.map(({ box }) => box.top + box.height / 2);
    if (Math.max(...middles) - Math.min(...middles) > 8) problems.push("한 줄이 아님");
    if (element.scrollWidth > element.clientWidth) problems.push(`머리글 넘침: ${element.scrollWidth}/${element.clientWidth}`);
    const page = document.documentElement;
    if (page.scrollWidth > page.clientWidth) problems.push(`화면 넘침: ${page.scrollWidth}/${page.clientWidth}`);
    return problems;
  });
}

/** 열린 목록이 단추 바로 아래에, 화면 안에, 지도·패널·주소 찾기보다 위에 있다. */
async function expectMenuOnTop(page: Page, button: Locator, name = "다른 화면"): Promise<void> {
  const list = menu(page, name);
  await expect(list).toBeVisible();
  const view = page.viewportSize()!;
  const box = (await list.boundingBox())!;
  const trigger = (await button.boundingBox())!;
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(view.width);
  expect(box.y).toBeGreaterThanOrEqual(trigger.y + trigger.height);
  expect(box.y - (trigger.y + trigger.height)).toBeLessThanOrEqual(20);
  expect(box.y + box.height).toBeLessThanOrEqual(view.height);
  const covered = await list.evaluate((nav) =>
    [...nav.querySelectorAll("a")]
      .filter((link) => {
        const item = link.getBoundingClientRect();
        return !link.contains(document.elementFromPoint(item.x + item.width / 2, item.y + item.height / 2));
      })
      .map((link) => link.getAttribute("href")),
  );
  expect(covered).toEqual([]);
}

test("'다른 화면' 메뉴로 다녀오면 지도는 보던 그대로이고, 다른 화면끼리도 옮긴다", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = collectErrors(page);
  await openMap(page, "available");
  await page.route(
    (url) => url.pathname === "/api/v1/datasets",
    (route) => route.fulfill({ json: { datasets: [] } }),
  );

  // 지도의 상태: 주소로 고른 격자, 지표, 과거 지도와 불투명도, 만든 구역
  const search = page.getByTestId("map-address-search").getByRole("textbox", { name: "주소로 찾기" });
  await search.fill("시험로 14-2");
  await search.press("Enter");
  await expect(cellPanel(page)).toContainText(CELL.cell_id);
  await layers(page).getByRole("radio", { name: "데이터 신뢰도" }).check();
  await historyBox(page).check();
  await opacity(page).fill("40");
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await zonePanel(page).getByRole("button", { name: "주소나 좌표로 만들기" }).click();
  await zonePanel(page).getByLabel("중심 경도").fill(HERE.lon.toFixed(6));
  await zonePanel(page).getByLabel("중심 위도").fill(HERE.lat.toFixed(6));
  await zonePanel(page).getByLabel("가로(동서, m)").fill("300");
  await zonePanel(page).getByLabel("세로(남북, m)").fill("200");
  await zonePanel(page).getByRole("button", { name: "사각형 만들기" }).click();
  const zoneName = zonePanel(page).getByRole("button", { name: "구역 1", exact: true });
  await expect(zoneName).toHaveAttribute("aria-pressed", "true");
  const seen = await settled(page);

  async function expectAsBefore(): Promise<void> {
    await expect(page).toHaveTitle("CHIGIS · 경주시 문화유산 사전 검토");
    expect(await settled(page)).toEqual(seen);
    await expect(cellId(page)).toHaveText(CELL.cell_id);
    await expect(layers(page).getByRole("radio", { name: "데이터 신뢰도" })).toBeChecked();
    await expect(historyBox(page)).toBeChecked();
    await expect(opacity(page)).toHaveValue("40");
    await expect(zoneName).toHaveAttribute("aria-pressed", "true");
    await expect(card(page).getByRole("heading", { name: "시험로 14-2" })).toBeVisible();
    expect(await kept(page)).toBe(true);
  }

  // 결과가 없는 기능(연도별 변화, 문헌, 법령, 업무, 분석 기록)은 메뉴에 없다.
  await menuButton(page).click();
  await expect(menuButton(page)).toHaveAttribute("aria-expanded", "true");
  const hrefs = () => menu(page).getByRole("link").evaluateAll((links) => links.map((link) => link.getAttribute("href")));
  expect(await hrefs()).toEqual(["/alternatives/", "/graph/", "/oldmap/", "/georef/", "/quality/"]);
  await expectMenuOnTop(page, menuButton(page));
  await menuButton(page).click();
  await expect(menu(page)).toBeHidden();

  await goByMenu(page, GRAPH, /\/graph\/$/);
  // 지금 화면을 표시하고, 그 항목을 고르면 고른 유산(주소의 #)이 남는다.
  await page.evaluate(() => (window.location.hash = "id=00000000000000001"));
  const site = page.getByRole("heading", { level: 2, name: "유산 시험용 가온사 삼층석탑" });
  await expect(site).toBeVisible();
  await menuButton(page).click();
  await expect(menuLink(page, GRAPH)).toHaveAttribute("aria-current", "page");
  await expect(menu(page).locator("[aria-current]")).toHaveCount(1);
  await menuLink(page, GRAPH).click();
  await expect(menu(page)).toBeHidden();
  await expect(menuButton(page)).toBeFocused();
  await expect(page).toHaveURL(/\/graph\/#id=00000000000000001$/);
  await expect(site).toBeVisible();

  await goByMenu(page, QUALITY, /\/quality\/$/);
  await goByMenu(page, OLDMAP, /\/oldmap\/$/);
  await goByMenu(page, "옛 지도 위치 맞춤 (시험판)", /\/georef\/$/);
  await backLink(page).click();
  await expectAsBefore();

  await goByMenu(page, GRAPH, /\/graph\/$/);
  await page.goBack();
  await expectAsBefore();
  expect(page.context().pages()).toHaveLength(1);
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

test("메뉴의 Esc는 메뉴만 닫는다: 열린 패널과 그리던 점이 남고 초점은 단추로 간다", async ({ page }) => {
  test.setTimeout(90_000);
  const errors = collectErrors(page);
  await openMap(page);

  // 자판: 단추에 초점을 두고 Enter, Tab으로 첫 항목, Esc
  await menuButton(page).focus();
  await page.keyboard.press("Enter");
  await expect(menu(page)).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(menu(page).getByRole("link").first()).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu(page)).toBeHidden();
  await expect(menuButton(page)).toBeFocused();
  await expect(layers(page)).toBeVisible();

  // Tab으로 마지막 항목을 지나면 닫히고, 지도를 눌러도 닫힌다.
  await page.keyboard.press("Enter");
  await expect(menu(page)).toBeVisible();
  const items = await menu(page).getByRole("link").count();
  for (let step = 0; step < items; step += 1) await page.keyboard.press("Tab");
  await expect(menu(page).getByRole("link").last()).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(menu(page)).toBeHidden();
  await menuButton(page).click();
  await expect(menu(page)).toBeVisible();
  const box = (await canvas(page).boundingBox())!;
  await page.mouse.click(box.x + box.width / 2 - 100, box.y + box.height / 2 + 100);
  await expect(menu(page)).toBeHidden();

  // 그리는 중
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await zonePanel(page).getByRole("button", { name: "다각형 그리기" }).click();
  await expect(bar(page)).toContainText("지도를 눌러 꼭짓점을 찍으세요");
  await settled(page);
  const click = async (dx: number, dy: number) => {
    const map = (await canvas(page).boundingBox())!;
    await page.mouse.click(map.x + map.width / 2 + dx, map.y + map.height / 2 + dy);
    await page.waitForTimeout(150);
  };
  await click(-60, -40);
  await click(20, -40);
  await menuButton(page).click();
  await page.keyboard.press("Escape");
  await expect(menu(page)).toBeHidden();
  await expect(menuButton(page)).toBeFocused();
  await expect(bar(page)).toContainText("지도를 눌러 꼭짓점을 찍으세요");
  await click(20, 40);
  await page.getByRole("button", { name: "그리기 완료" }).click();
  // 세 점이 모두 남아 있어야 구역이 만들어진다.
  await expect(zonePanel(page).getByRole("button", { name: "구역 1", exact: true })).toBeVisible();

  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

for (const { language, names } of [
  { language: "ko", names: { menu: "다른 화면", graph: GRAPH, info: "정보", search: "주소로 찾기" } },
  { language: "en", names: { menu: "More screens", graph: "Explore heritage connections", info: "Info", search: "Find by address" } },
] as const) {
  test(`360px(${language}): 겹치거나 넘치는 곳이 없고 목록이 화면 안에서 지도와 패널 위에 열린다`, async ({ page }) => {
    test.setTimeout(90_000);
    const errors = collectErrors(page);
    await page.setViewportSize({ width: 360, height: 740 });
    await page.addInitScript((value) => window.localStorage.setItem("chigis.language.v1", value), language);
    await openMap(page, "available");
    const banner = page.getByRole("banner");
    const button = menuButton(page, names.menu);
    expect(await headerProblems(banner)).toEqual([]);
    // 480px 이하에서는 세 줄 아이콘만 보인다(이름은 그대로).
    await expect(button.locator("span")).toBeHidden();

    // 주소 찾기 칸, 정보 패널 위에도 열린다. 메뉴의 Esc는 뒤의 패널을 닫지 않는다.
    const search = page.getByTestId("map-address-search").getByRole("textbox", { name: names.search });
    await search.fill("시험로 14-2");
    await button.click();
    await expectMenuOnTop(page, button, names.menu);
    await button.click();
    await banner.getByRole("button", { name: names.info, exact: true }).click();
    const info = panel(page, names.info);
    await expect(info).toBeVisible();
    await button.click();
    await expectMenuOnTop(page, button, names.menu);
    await page.keyboard.press("Escape");
    await expect(menu(page, names.menu)).toBeHidden();
    await expect(info).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(info).toBeHidden();

    // 다른 화면의 머리글
    await button.click();
    await menu(page, names.menu).getByRole("link", { name: names.graph, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: names.graph })).toBeVisible();
    const header = page.locator("main header");
    expect(await headerProblems(header)).toEqual([]);
    await menuButton(page, names.menu).click();
    await expectMenuOnTop(page, menuButton(page, names.menu), names.menu);
    expect(await headerProblems(header)).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(menuButton(page, names.menu)).toBeFocused();
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });
}

for (const { language, name } of [
  { language: "ko", name: "다른 화면" },
  { language: "en", name: "More screens" },
] as const) {
  test(`폭을 바꿔도(${language}) 머리글이 한 줄이고 겹치지 않으며 목록이 화면 안에 있다`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.addInitScript((value) => window.localStorage.setItem("chigis.language.v1", value), language);
    await openMap(page, "available");
    const banner = page.getByRole("banner");
    const button = menuButton(page, name);
    const problems: string[] = [];
    for (const width of [360, 390, 480, 481, 500, 519, 520, 560, 639, 640, 700, 767, 768, 839, 840, 1023, 1024, 1440]) {
      await page.setViewportSize({ width, height: 800 });
      await expectMapState(page, "ready");
      problems.push(...(await headerProblems(banner)).map((problem) => `${width}px ${problem}`));
      // 480px 이하는 아이콘만, 넓으면 글
      await expect(button.locator("span")).toBeVisible({ visible: width > 480 });
      await button.click();
      await expectMenuOnTop(page, button, name);
      await button.click();
    }
    expect(problems).toEqual([]);
  });
}

test("낮은 화면에서는 목록이 안에서 스크롤하고, 인쇄에는 없으며, 고대비에서 테두리가 보인다", async ({ page }) => {
  await openMap(page, "available");
  // 모든 기능의 결과가 있는 서버
  await page.route(
    (url) => url.pathname === "/api/v1/features",
    (route) =>
      route.fulfill({
        json: Object.fromEntries(
          ["georef", "graph", "oldmap", "embedding", "timeline", "terrain", "literature", "laws", "workflow", "runs"].map(
            (key) => [key, "available"],
          ),
        ),
      }),
  );
  await page.reload();
  await expectMapState(page, "ready");
  await page.setViewportSize({ width: 360, height: 420 });
  await menuButton(page).click();
  await expect(menu(page).getByRole("link")).toHaveCount(10);
  const sizes = await menu(page).evaluate((nav) => ({ scroll: nav.scrollHeight, client: nav.clientHeight }));
  expect(sizes.scroll).toBeGreaterThan(sizes.client);
  const box = (await menu(page).boundingBox())!;
  expect(box.y + box.height).toBeLessThanOrEqual(420);
  const last = menu(page).getByRole("link", { name: QUALITY, exact: true });
  await last.scrollIntoViewIfNeeded();
  await expect(last).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => window.scrollY)).toBe(0);

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ forcedColors: "active" });
  const border = await menu(page).evaluate((nav) => {
    const style = getComputedStyle(nav);
    return { style: style.borderTopStyle, width: parseFloat(style.borderTopWidth), color: style.borderTopColor };
  });
  expect(border.style).toBe("solid");
  expect(border.width).toBeGreaterThanOrEqual(1);
  expect(border.color).not.toBe("rgba(0, 0, 0, 0)");
  await page.emulateMedia({ forcedColors: null, media: "print" });
  await expect(menu(page)).toBeHidden();
  await expect(menuButton(page)).toBeHidden();
});

test("기능 상태를 받지 못해도 메뉴는 열리고 자료 품질은 보인다", async ({ page }) => {
  const errors = collectErrors(page);
  await serve(page);
  await page.route(
    (url) => url.pathname === "/api/v1/features",
    (route) => route.fulfill({ status: 500, json: {} }),
  );
  await page.goto("/");
  await expectMapState(page, "ready");

  await menuButton(page).click();
  await expect(menu(page).getByRole("link")).toHaveCount(2);
  await expect(menuLink(page, QUALITY)).toBeVisible();
  expect(errors.pageErrors).toEqual([]);
});

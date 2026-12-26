/**
 * 도로명주소로 위치 찾기. 주소 검색의 응답은 시험용 자료(지어낸 도로·동 이름, 임의의 자리)를 page.route로 준다. 실제 주소가 아니다.
 * 자리는 분석 시험 자료의 격자 가운데에 둔다(격자 고르기를 함께 보려고).
 */
import { expect, test, type Locator, type Page } from "@playwright/test";
import { makeMatch, makeResponse } from "../src/lib/address/testing";
import type { AddressMatch, AddressPlace, AddressSearchResponse, PlaceBasis } from "../src/lib/api/addresses";
import { makeZoneAnalysis } from "../src/test-utils/api-fixtures";
import {
  canvas,
  centerOf,
  collectErrors,
  expectMapState,
  fixtureCell,
  mapContainer,
  serveAnalysisFixtures,
  settledScale,
  useFakeBasemap,
} from "./helpers";
import { decodePng, hexToRgb, isClose } from "./png";

const INK = hexToRgb("#1b262b");

const CELL_A = fixtureCell(2, 4);
const CELL_B = fixtureCell(3, 3);
const CELL_C = fixtureCell(4, 4);
const A = centerOf(CELL_A);
const B = centerOf(CELL_B);
const C = centerOf(CELL_C);

/** 점에서 `meters`만큼의 네모(서버가 주는 `bounds`의 모양) */
function around({ lon, lat }: { lon: number; lat: number }, meters: number): AddressPlace["bounds"] {
  const dLat = meters / 110_950;
  const dLon = meters / (111_320 * Math.cos((lat * Math.PI) / 180));
  const round = (value: number) => Number(value.toFixed(6));
  return [round(lon - dLon), round(lat - dLat), round(lon + dLon), round(lat + dLat)];
}

function place(basis: PlaceBasis, overrides: Partial<AddressPlace>): AddressPlace {
  return { ...makeMatch(basis).place, ...overrides };
}

/** 건물 근처(가게 좌표) */
const SHOP: AddressMatch = makeMatch("shops", {
  id: "e2e-a",
  place: place("shops", { ...A, bounds: around(A, 100) }),
});
/** 어림한 자리(150m) */
const ESTIMATE: AddressMatch = makeMatch("road_shape", {
  id: "e2e-b",
  road_address: "시험로 30",
  lot_address: "가상동 45",
  building_name: null,
  place: place("road_shape", { ...B, bounds: around(B, 150) }),
});
/** 범위만 아는 자리 */
const AREA: AddressMatch = makeMatch("town", {
  id: "e2e-c",
  road_address: "시험로 99",
  lot_address: "가상동 산 1",
  building_name: null,
  place: place("town", { bounds: around(C, 900) }),
});

const MANY = [
  SHOP,
  ESTIMATE,
  AREA,
  ...Array.from({ length: 7 }, (_, index) => ({ ...ESTIMATE, id: `e2e-m${index}`, road_address: `시험로 ${40 + index}` })),
];

function answer(query: string): AddressSearchResponse {
  if (query === "시험로 14-2") return makeResponse({ matches: [SHOP] });
  if (query === "시험로 30") return makeResponse({ matches: [ESTIMATE] });
  if (query === "가상동") return makeResponse({ matches: [AREA] });
  if (query === "시험로 15") return makeResponse({ outcome: "near", total: 2, matches: [SHOP, ESTIMATE] });
  if (query === "시험로") return makeResponse({ total: 361, matches: MANY });
  const roads = query === "시험" ? ["시험로", "시험로1길"] : [];
  return makeResponse({ outcome: "none", query: null, total: 0, matches: [], roads });
}

type AddressServer = "ready" | "missing" | "not_built";

interface Errors {
  pageErrors: string[];
  consoleErrors: string[];
  mapWarnings: string[];
}

let errors: Errors;

test.beforeEach(async ({ page }) => {
  await useFakeBasemap(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const mapWarnings: string[] = [];
  // 지도 오류는 앱이 경고로 남긴다.
  page.on("console", (message) => {
    if (message.type() === "warning" && message.text().startsWith("지도에서 오류가 났습니다.")) {
      mapWarnings.push(message.text());
    }
  });
  errors = { ...collectErrors(page), mapWarnings };
});

test.afterEach(() => {
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
  expect(errors.mapWarnings).toEqual([]);
});

interface App {
  /** 주소 검색에 온 `q` */
  queries: string[];
}

async function openApp(page: Page, server: AddressServer = "ready"): Promise<App> {
  await serveAnalysisFixtures(page, "ready");
  const queries: string[] = [];
  await page.route(
    (url) => url.pathname === "/api/v1/addresses/search",
    (route) => {
      const query = new URL(route.request().url()).searchParams.get("q") ?? "";
      queries.push(query);
      if (server === "missing") return route.fulfill({ status: 404, json: { detail: "Not Found" } });
      if (server === "not_built") {
        const none = makeResponse({ available: false, outcome: "none", query: null, total: 0, matches: [] });
        return route.fulfill({ json: none });
      }
      return route.fulfill({ json: answer(query) });
    },
  );
  await page.route(
    (url) => url.pathname === "/api/v1/zones/analyze",
    (route) => route.fulfill({ json: makeZoneAnalysis() }),
  );
  await page.goto("/");
  await expectMapState(page, "ready");
  return { queries };
}

const mapBox = (page: Page): Locator => page.getByTestId("map-address-search");
const mapInput = (page: Page): Locator => mapBox(page).getByRole("textbox", { name: "주소로 찾기" });
const card = (page: Page): Locator => mapBox(page).getByRole("region", { name: "고른 주소" });
const results = (page: Page): Locator => mapBox(page).getByRole("list", { name: "찾은 주소" });
const cellPanel = (page: Page): Locator => page.getByRole("complementary", { name: "선택한 격자" });
const zonePanel = (page: Page): Locator => page.getByRole("complementary", { name: "개발 구역" });

async function search(page: Page, query: string): Promise<void> {
  await mapInput(page).fill(query);
  await mapInput(page).press("Enter");
}

/** 지도 칸의 크기가 바뀌고(패널) 움직임이 끝날 때까지 */
async function mapSettled(page: Page): Promise<void> {
  await expect
    .poll(async () => {
      const [outer, inner] = await Promise.all([mapContainer(page).boundingBox(), canvas(page).boundingBox()]);
      return outer && inner ? Math.abs(outer.width - inner.width) + Math.abs(outer.height - inner.height) : -1;
    })
    .toBeLessThanOrEqual(1);
  await settledScale(page);
}

async function canvasCenter(page: Page): Promise<{ x: number; y: number }> {
  const box = (await canvas(page).boundingBox())!;
  return { x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2) };
}

/** 지도 가운데를 둘러싼 네모 안의 ink 색 화소 수 */
async function inkAround(page: Page, size: number): Promise<number> {
  const { x, y } = await canvasCenter(page);
  const clip = { x: x - size / 2, y: y - size / 2, width: size, height: size };
  const image = decodePng(await page.screenshot({ clip, type: "png" }));
  let count = 0;
  for (let row = 0; row < image.height; row += 1) {
    for (let column = 0; column < image.width; column += 1) {
      if (isClose(image.pixel(column, row), INK, 24)) count += 1;
    }
  }
  return count;
}

/** 지도 가운데의 점 표시(반지름 6px) */
const dot = (page: Page) => expect.poll(() => inkAround(page, 6), { message: "가운데 점" });

async function openZoneForm(page: Page): Promise<void> {
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await zonePanel(page).getByRole("button", { name: "주소나 좌표로 만들기" }).click();
}

test.describe("지도에서 찾기", () => {
  test("1. 건물의 자리를 알면 카드와 표시를 보이고 그 자리의 격자를 고른다", async ({ page }) => {
    const app = await openApp(page);
    await expect(mapInput(page)).toHaveAttribute("placeholder", "도로명주소, 지번, 건물 이름");

    await search(page, "시험로 14-2");

    await expect(card(page).getByRole("heading", { name: "시험로 14-2" })).toBeFocused();
    await expect(card(page)).toContainText("시험빌딩");
    await expect(card(page)).toContainText("지번 가상동 12-3");
    await expect(card(page)).toContainText("이 건물에 있는 가게의 좌표로 찍은 자리입니다.");
    await expect(card(page)).toContainText("표시한 자리의 격자를 골랐습니다.");
    await expect(cellPanel(page)).toContainText(CELL_A.cell_id);
    expect(app.queries).toEqual(["시험로 14-2"]);
    await mapSettled(page);
    await dot(page).toBeGreaterThan(20);

    await card(page).getByRole("button", { name: "지우기" }).click();

    await expect(card(page)).toBeHidden();
    await expect(mapInput(page)).toBeFocused();
    await dot(page).toBe(0);
  });

  test("2. 어림한 자리는 원만 그리고 격자를 고르지 않는다. 지도에서 건물을 누르면 그 격자를 본다", async ({ page }) => {
    await openApp(page);

    await search(page, "시험로 30");

    await expect(card(page)).toContainText("도로 모양과 번호로 어림한 자리입니다.");
    await expect(card(page)).toContainText(
      "실제 건물은 대개 원(150m) 안에 있습니다. 지도에서 건물을 찾아 누르면 그 격자를 봅니다.",
    );
    await mapSettled(page);
    await expect(cellPanel(page)).toBeHidden();
    // 원은 있고 가운데 점은 없다.
    // 16단계에서 150m는 약 155px이다.
    await expect.poll(() => inkAround(page, 360), { message: "점선 원" }).toBeGreaterThan(100);
    expect(await inkAround(page, 24)).toBe(0);
    await expect(card(page).getByRole("button", { name: "이 자리의 격자 보기" })).toHaveCount(0);

    const center = await canvasCenter(page);
    await page.mouse.click(center.x + 30, center.y + 30);

    await expect(cellPanel(page)).toContainText(CELL_B.cell_id);
    await expect(card(page)).not.toContainText("표시한 자리의 격자를 골랐습니다.");
  });

  test("3. 범위만 아는 주소는 네모만 보이고 격자를 고르지 않는다", async ({ page }) => {
    await openApp(page);

    await search(page, "가상동");

    await expect(card(page)).toContainText("이 주소의 자리는 모릅니다. 가상동의 대략적인 범위를 보입니다.");
    await mapSettled(page);
    await expect(cellPanel(page)).toBeHidden();
    await expect(card(page).getByRole("button", { name: "이 자리의 격자 보기" })).toHaveCount(0);
    const box = (await canvas(page).boundingBox())!;
    await expect
      .poll(() => inkAround(page, Math.min(box.width, box.height) - 2), { message: "점선 네모" })
      .toBeGreaterThan(200);
    expect(await inkAround(page, 40)).toBe(0);
  });

  test("4. 없는 번호는 가까운 번호를, 많으면 건수를, 없으면 도로 이름을 알린다", async ({ page }) => {
    const app = await openApp(page);

    await search(page, "시험로 15");
    await expect(mapBox(page).getByRole("status")).toContainText("그 번호는 자료에 없습니다. 가까운 번호를 보입니다.");
    await expect(results(page).getByRole("button")).toHaveCount(2);
    await expect(results(page)).toContainText("건물 근처");
    await expect(results(page)).toContainText("어림 150m");

    await search(page, "시험로");
    await expect(mapBox(page).getByRole("status")).toContainText(
      "모두 361건 가운데 10건입니다. 번호까지 적으면 좁혀집니다.",
    );
    const list = (await results(page).boundingBox())!;
    expect(list.height).toBeLessThanOrEqual(900 / 2);
    await expect(results(page)).toContainText("범위만 앎");

    await search(page, "시험");
    await expect(mapBox(page)).toContainText("이 도로를 찾으셨나요?");
    await mapBox(page).getByRole("button", { name: "시험로", exact: true }).click();
    await expect(results(page)).toBeVisible();
    await expect(mapInput(page)).toHaveValue("시험로");
    expect(app.queries.at(-1)).toBe("시험로");

    await search(page, "시험로");
    await results(page).getByRole("button", { name: /시험로 30/ }).click();
    await expect(results(page)).toBeHidden();
    await expect(card(page).getByRole("heading", { name: "시험로 30" })).toBeFocused();
  });

  test("5. 자판만으로 찾고, 고르고, 지운다. Esc는 결과만 닫는다", async ({ page }) => {
    await openApp(page);
    await mapInput(page).focus();
    await page.keyboard.type("시험로 15");
    await page.keyboard.press("Enter");
    await expect(results(page)).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(results(page)).toBeHidden();
    await expect(mapInput(page)).toBeFocused();

    await page.keyboard.press("Enter");
    await expect(results(page)).toBeVisible();
    // 칸 → 찾기 → 첫 결과 → 둘째 결과
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(card(page).getByRole("heading", { name: "시험로 30" })).toBeFocused();

    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(card(page)).toBeHidden();
    await expect(mapInput(page)).toBeFocused();
    await expect(mapInput(page)).toHaveValue("시험로 15");
  });

  test("6. 구역을 그리는 동안에는 찾는 칸을 감추고 표시는 남긴다", async ({ page }) => {
    await openApp(page);
    await search(page, "시험로 14-2");
    await expect(cellPanel(page)).toBeVisible();
    await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();

    await zonePanel(page).getByRole("button", { name: "다각형 그리기" }).click();
    await expect(page.getByRole("region", { name: "그리기 안내" })).toBeVisible();

    await expect(mapBox(page)).toBeHidden();
    await mapSettled(page);
    await dot(page).toBeGreaterThan(20);

    await page.getByRole("region", { name: "그리기 안내" }).getByRole("button", { name: "취소" }).click();
    await expect(mapBox(page)).toBeVisible();
    await expect(card(page)).toContainText("시험빌딩");
  });
});

test.describe("주소로 개발 구역 만들기", () => {
  test("7. 주소로 좌표를 채워 구역을 만들고 분석한다. 주소 칸의 Enter는 구역을 만들지 않는다", async ({ page }) => {
    await openApp(page);
    await openZoneForm(page);
    const panel = zonePanel(page);
    const address = panel.getByRole("textbox", { name: "주소로 찾기" });
    // 화면에서는 주소 칸이 좌표 칸 위에 있다.
    const lon = panel.getByLabel("중심 경도");
    expect((await address.boundingBox())!.y).toBeLessThan((await lon.boundingBox())!.y);
    await panel.getByLabel("가로(동서, m)").fill("300");
    await panel.getByLabel("세로(남북, m)").fill("200");

    await address.fill("시험로 14-2");
    await address.press("Enter");

    await expect(panel.getByText("‘시험로 14-2’의 자리로 채웠습니다.")).toBeFocused();
    await expect(lon).toHaveValue(A.lon.toFixed(6));
    await expect(panel.getByLabel("중심 위도")).toHaveValue(A.lat.toFixed(6));
    await expect(panel.getByRole("button", { name: /^구역 1|시험로/ })).toHaveCount(0);
    // 지도 위 카드에도 보이고, 격자는 고르지 않는다(구역 패널이 그대로다).
    await expect(card(page)).toContainText("시험빌딩");
    await expect(cellPanel(page)).toBeHidden();
    await mapSettled(page);
    await dot(page).toBeGreaterThan(20);

    await expect(panel.getByRole("checkbox", { name: "구역 이름으로 ‘시험로 14-2’ 쓰기" })).toBeChecked();
    await panel.getByRole("button", { name: "사각형 만들기" }).click();

    await expect(panel.getByRole("button", { name: "시험로 14-2", exact: true })).toHaveAttribute("aria-pressed", "true");
    await panel.getByLabel("개발 유형").selectOption("housing");
    await panel.getByRole("button", { name: /^분석/ }).click();
    await expect(page.getByRole("region", { name: "분석 결과" })).toContainText("시험용 권고 문장입니다.");
  });

  test("8. 자판만으로 주소를 골라 구역을 만든다. 어림한 자리는 확인해 달라고 한다", async ({ page }) => {
    await openApp(page);
    await openZoneForm(page);
    const panel = zonePanel(page);
    const address = panel.getByRole("textbox", { name: "주소로 찾기" });

    await address.focus();
    await page.keyboard.type("시험로 30");
    await page.keyboard.press("Enter");
    await expect(
      panel.getByText(
        "‘시험로 30’의 어림한 자리로 채웠습니다. 실제 건물은 대개 150m 안에 있으니 지도에서 확인해 주세요.",
      ),
    ).toBeFocused();
    // 문장 → 확인란 → 경도 → 위도 → 지도 중심 → 가로 → 세로
    for (let step = 0; step < 5; step += 1) await page.keyboard.press("Tab");
    await expect(panel.getByLabel("가로(동서, m)")).toBeFocused();
    await page.keyboard.type("300");
    await page.keyboard.press("Tab");
    await page.keyboard.type("200");
    await page.keyboard.press("Enter");

    await expect(panel.getByRole("button", { name: "시험로 30", exact: true })).toHaveAttribute("aria-pressed", "true");
  });

  test("8-2. 펼침 단추에서 Tab으로 주소 칸에 닿아, 목록에서 고르고 크기를 적어 만든다", async ({ page }) => {
    await openApp(page);
    await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).focus();
    await page.keyboard.press("Enter");
    const panel = zonePanel(page);
    await expect(panel.getByRole("heading", { level: 2 })).toBeFocused();
    await panel.getByRole("button", { name: "주소나 좌표로 만들기" }).focus();
    await page.keyboard.press("Enter");

    // 펼친 곳의 첫 칸이 주소 칸이다(화면의 차례와 같다).
    await page.keyboard.press("Tab");
    await expect(panel.getByRole("textbox", { name: "주소로 찾기" })).toBeFocused();
    await page.keyboard.type("시험로 15");
    await page.keyboard.press("Enter");
    await expect(panel.getByRole("list", { name: "찾은 주소" })).toBeVisible();
    // 칸 → 찾기 → 첫 결과 → 둘째 결과
    for (let step = 0; step < 3; step += 1) await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");

    await expect(panel.getByText(/^‘시험로 30’의 어림한 자리로 채웠습니다/)).toBeFocused();
    // 문장 → 확인란 → 경도 → 위도 → 지도 중심 → 가로 → 세로
    for (let step = 0; step < 5; step += 1) await page.keyboard.press("Tab");
    await expect(panel.getByLabel("가로(동서, m)")).toBeFocused();
    await page.keyboard.type("300");
    await page.keyboard.press("Tab");
    await page.keyboard.type("200");
    await page.keyboard.press("Enter");

    await expect(panel.getByRole("button", { name: "시험로 30", exact: true })).toHaveAttribute("aria-pressed", "true");
  });

  test("9. 범위만 아는 주소는 좌표를 채우지 않는다", async ({ page }) => {
    await openApp(page);
    await openZoneForm(page);
    const panel = zonePanel(page);
    const address = panel.getByRole("textbox", { name: "주소로 찾기" });

    await address.fill("가상동");
    await address.press("Enter");

    await expect(
      panel.getByText("이 주소는 가상동의 범위만 압니다. 지도에서 자리를 확인해 좌표를 넣거나 구역을 직접 그려 주세요."),
    ).toBeVisible();
    await expect(panel.getByLabel("중심 경도")).toHaveValue("");
    await expect(panel.getByRole("checkbox")).toHaveCount(0);
  });
});

test.describe("자료가 없는 서버", () => {
  for (const [name, server] of [
    ["주소를 모르는 서버(404)", "missing"],
    ["주소 자료를 만들지 않은 서버", "not_built"],
  ] as const) {
    test(`10. ${name}는 만드는 명령을 알린다`, async ({ page }) => {
      await openApp(page, server);

      await search(page, "시험로");

      await expect(mapBox(page).getByRole("status")).toContainText(
        "주소 자료를 아직 만들지 않았습니다. 서버에서 uv run chigis fetch와 uv run python -m chigis.address를 차례로 실행하면 쓸 수 있습니다.",
      );
      await expect(mapInput(page)).toHaveValue("시험로");
    });
  }
});

/** 상자 안의 것이 상자 밖으로 넘치지 않는지 */
const overflowOf = (locator: Locator): Promise<number> => locator.evaluate((node) => node.scrollWidth - node.clientWidth);

async function expectFits(page: Page): Promise<void> {
  const box = (await mapBox(page).boundingBox())!;
  const map = (await mapContainer(page).boundingBox())!;
  expect(box.x).toBeGreaterThanOrEqual(map.x);
  expect(box.x + box.width).toBeLessThanOrEqual(map.x + map.width);
  const zoom = (await page.locator(".maplibregl-ctrl-top-right").boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(zoom.x);
  expect(await overflowOf(mapBox(page))).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  // 자료 상태 표시는 상자 아래로 밀린다.
  const badge = (await page.getByTestId("data-status").boundingBox())!;
  expect(badge.y).toBeGreaterThanOrEqual(box.y + box.height);
}

for (const width of [1024, 360]) {
  test.describe(`${width}px`, () => {
    test.use({ viewport: { width, height: width === 360 ? 740 : 768 } });

    test(`11. ${width}px에서 겹치거나 넘치지 않는다`, async ({ page }) => {
      await openApp(page);
      await expectFits(page);

      await search(page, "시험로");
      await expect(results(page)).toBeVisible();
      await expectFits(page);
      const list = (await results(page).boundingBox())!;
      expect(list.height).toBeLessThanOrEqual(page.viewportSize()!.height / 2);

      await results(page).getByRole("button", { name: /시험빌딩/ }).click();
      await expect(card(page)).toBeVisible();
      if (width === 360) {
        // 좁은 화면에서는 저절로 고르지 않고 단추를 둔다.
        await expect(cellPanel(page)).toBeHidden();
        await expectFits(page);
        await card(page).getByRole("button", { name: "이 자리의 격자 보기" }).click();
      }
      await expect(cellPanel(page)).toContainText(CELL_A.cell_id);

      if (width === 1024) {
        await mapSettled(page);
        await expectFits(page);
        await page.getByRole("button", { name: "개발 구역", exact: true }).click();
        await zonePanel(page).getByRole("button", { name: "주소나 좌표로 만들기" }).click();
        expect(await overflowOf(zonePanel(page))).toBe(0);
      }
    });
  });
}

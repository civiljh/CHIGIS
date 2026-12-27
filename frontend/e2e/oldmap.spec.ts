/**
 * 옛 지도에서 읽은 땅 쓰임 `/oldmap/`. 결과, 벡터 타일, 옛 지도 그림, 배경지도를 시험용 자료(지어낸 값)로
 * 대신한다. 타일은 모든 곳이 같은 값인 칸이며 실제 지도가 아니다.
 */
import { expect, test, type BrowserContext, type Locator, type Page, type Route } from "@playwright/test";
import { makeGeorefResult } from "../src/lib/georef/testing";
import { makeHistoryMap } from "../src/lib/histmap/testing";
import { fakeLandArchive, fakeSymbolArchive, makeOldmapResult } from "../src/lib/oldmap/testing";
import {
  BASEMAP_HOST,
  FAKE_BACKGROUND,
  FAKE_STYLE,
  canvas,
  collectErrors,
  expectMapState,
  serveAnalysisFixtures,
} from "./helpers";
import { fakeHistoryArchive } from "./history-tiles";
import { decodePng, hexToRgb, isClose, type Image, type Rgb } from "./png";

const GEOREF = makeGeorefResult();
const HISTORY = makeHistoryMap();
const PICTURE_COLOR = "#2b5a8a";
const ROAD_COLOR = "#00e5ff";

/** 색을 서로 구별하려고 고른 값: 옛 황무지, 지금 시가지, 변화 '그대로' */
const SURE_CELLS = { k: 4, l: 3, n: 2, c: 0 };
/** 확실함이 낮아 `c`가 없는 칸 */
const LOW_CELLS = { k: 4, l: 1, n: 2 };

/** 지도 가운데를 가로지르는 도로가 있는 가짜 배경지도. 칸이 선 아래에 있는지 본다. */
const STYLE_WITH_ROAD = {
  ...FAKE_STYLE,
  sources: {
    road: {
      type: "geojson",
      data: {
        type: "Feature",
        properties: {},
        geometry: { type: "LineString", coordinates: [[128.0, 35.8555], [130.5, 35.8555]] },
      },
    },
  },
  layers: [...FAKE_STYLE.layers, { id: "road", type: "line", source: "road", paint: { "line-color": ROAD_COLOR, "line-width": 14 } }],
};

/** 범위 요청(206)으로 읽는 파일 */
function ranged(route: Route, body: Buffer): Promise<void> {
  const range = /^bytes=(\d+)-(\d+)$/.exec(route.request().headers()["range"] ?? "");
  if (!range) return route.fulfill({ status: 200, body, contentType: "application/vnd.pmtiles" });
  const start = Number(range[1]);
  const end = Math.min(Number(range[2]), body.length - 1);
  return route.fulfill({
    status: 206,
    body: body.subarray(start, end + 1),
    headers: {
      "Content-Type": "application/vnd.pmtiles",
      "Content-Range": `bytes ${start}-${end}/${body.length}`,
      "Accept-Ranges": "bytes",
    },
  });
}

type Reply = "ready" | "not_made" | "broken";
interface Options {
  reply?: Reply;
  cells?: Record<string, number>;
  trial?: boolean;
}

async function serve(context: BrowserContext, { reply = "ready", cells = SURE_CELLS, trial = true }: Options = {}): Promise<void> {
  const archives: Record<string, Buffer> = {
    "/tiles/oldmap.pmtiles": Buffer.from(fakeLandArchive(cells)),
    "/tiles/oldmap-symbols.pmtiles": Buffer.from(fakeSymbolArchive(2)),
    "/tiles/georef.pmtiles": fakeHistoryArchive(PICTURE_COLOR, GEOREF.tiles.bounds),
    "/tiles/history.pmtiles": fakeHistoryArchive(PICTURE_COLOR, HISTORY.tiles.bounds),
  };
  const json = (pathname: string, body: (route: Route) => Parameters<Route["fulfill"]>[0]) =>
    context.route(
      (url) => url.pathname === pathname,
      (route) => route.fulfill(body(route)),
    );
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: STYLE_WITH_ROAD }));
  await json("/api/v1/features", () => ({ json: { georef: "missing", graph: "missing", oldmap: "available", embedding: "missing" } }));
  await json("/api/v1/history-map", () => ({ json: { available: true, map: HISTORY } }));
  await json("/api/v1/georef", () => ({ json: trial ? { available: true, result: GEOREF } : { available: false, result: null } }));
  await json("/api/v1/oldmap", (route) => {
    if (reply === "broken") {
      const error = { code: "data_not_ready", message: "시험용 안내: 옛 지도 결과를 다시 만들어 주세요.", details: null };
      return { status: 503, json: { error } };
    }
    if (reply === "not_made") return { json: { available: false, result: null } };
    const language = route.request().headers()["accept-language"] === "en" ? "en" : "ko";
    return { json: { available: true, result: makeOldmapResult(language) } };
  });
  await context.route(
    (url) => url.pathname in archives,
    (route) => ranged(route, archives[new URL(route.request().url()).pathname]!),
  );
}

async function open(page: Page): Promise<void> {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/oldmap/");
  await expectMapState(page, "ready");
}

/** 지도 캔버스 안 (가로, 세로 비율) 둘레 16×16화소 */
async function patch(page: Page, fx: number, fy: number): Promise<Image> {
  const box = (await canvas(page).boundingBox())!;
  const [x, y] = [Math.floor(box.x + box.width * fx), Math.floor(box.y + box.height * fy)];
  return decodePng(await page.screenshot({ clip: { x: x - 8, y: y - 8, width: 16, height: 16 }, type: "png" }));
}

const pixels = (image: Image): Rgb[] =>
  Array.from({ length: image.width * image.height }, (_, at) => image.pixel(at % image.width, Math.floor(at / image.width)));

const share = (colors: readonly Rgb[], hex: string): number =>
  colors.filter((color) => isClose(color, hexToRgb(hex), 4)).length / colors.length;

/** 도로에서 떨어진 자리가 거의 모두 그 색이다. */
async function expectFill(page: Page, hex: string): Promise<void> {
  await expect.poll(async () => share(pixels(await patch(page, 0.4, 0.68)), hex), { message: `지도 색 ${hex}` }).toBeGreaterThan(0.99);
}

const swatches = (page: Page) =>
  page.getByRole("region", { name: /^(범례|Legend)$/ }).locator("[data-swatch]").evaluateAll((nodes) =>
    nodes.map((node) => ({ value: node.getAttribute("data-swatch"), shown: getComputedStyle(node).backgroundColor })),
  );

const spot = (page: Page) => page.getByRole("region", { name: "누른 자리" }).getByRole("status");

const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/** 넓은 화면은 패널만 구르고 문서는 창보다 길어지지 않는다. */
const tallerThanWindow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollHeight - document.documentElement.clientHeight);

const strayHangul = (page: Page) =>
  page.evaluate(() => {
    const hangul = /[가-힣]/;
    const found: string[] = [];
    const outside = (element: Element | null) => !element?.closest('[lang="ko"]');
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent ?? "";
      if (node.parentElement?.closest("script, style")) continue;
      if (hangul.test(text) && outside(node.parentElement)) found.push(text);
    }
    for (const element of document.body.querySelectorAll("[aria-label], [title], [aria-valuetext]")) {
      for (const name of ["aria-label", "title", "aria-valuetext"]) {
        const value = element.getAttribute(name) ?? "";
        if (hangul.test(value) && outside(element)) found.push(value);
      }
    }
    return found;
  });

function expectNoErrors(errors: ReturnType<typeof collectErrors>): void {
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
}

async function expectOneLine(control: Locator): Promise<void> {
  expect((await control.boundingBox())!.height).toBeLessThanOrEqual(34);
}

test("지도 화면의 과거 지도 묶음에서 같은 창으로 연다", async ({ page, context }) => {
  await serveAnalysisFixtures(context as unknown as Page);
  await serve(context);
  await page.goto("/");
  await expectMapState(page, "ready");
  const link = page.getByRole("group", { name: "과거 지도", exact: true }).getByRole("link", {
    name: "옛 지도에서 읽은 땅 쓰임",
  });

  const errors = collectErrors(page);
  await link.click();

  await expect(page).toHaveURL(/\/oldmap\/$/);
  await expect(page).toHaveTitle("옛 지도에서 읽은 땅 쓰임 · CHIGIS");
  await expect(page.getByRole("heading", { level: 1, name: "옛 지도에서 읽은 땅 쓰임" })).toBeVisible();
  await expect(page.getByRole("region", { name: "얼마나 맞나" })).toContainText("시험 칸 96곳 가운데 81곳");
  expect(context.pages()).toHaveLength(1);
  expectNoErrors(errors);
});

test("보는 지도를 바꾸면 범례와 같은 색으로 칠하고, 도로는 칸 위에 남는다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await open(page);

  await expectFill(page, "#a94300");
  // 도로가 지나는 가운데에는 도로의 색이 칸 위에 보인다.
  await expect.poll(async () => share(pixels(await patch(page, 0.4, 0.5)), ROAD_COLOR)).toBeGreaterThan(0.3);
  expect((await swatches(page)).find((item) => item.value === "#a94300")!.shown).toBe("rgb(169, 67, 0)");

  await page.getByRole("radio", { name: "지금의 땅" }).check();
  await expectFill(page, "#d5419a");
  expect((await swatches(page)).map((item) => item.value)).toContain("#d5419a");

  await page.getByRole("radio", { name: "변화" }).check();
  await expectFill(page, "#c3ccd0");
  expect((await swatches(page))[0]).toEqual({ value: "#c3ccd0", shown: "rgb(195, 204, 208)" });

  await page.getByRole("radio", { name: "옛 땅 쓰임" }).check();
  await expectFill(page, "#a94300");
  expectNoErrors(errors);
});

test("확실함이 낮은 칸에는 흰 빗금을 겹치고, 변화에서는 칠하지 않는다", async ({ page, context }) => {
  await serve(context, { cells: LOW_CELLS });
  const errors = collectErrors(page);
  await open(page);

  await expect
    .poll(async () => {
      const colors = pixels(await patch(page, 0.4, 0.68));
      return share(colors, "#ffffff") > 0.1 && share(colors, "#a94300") > 0.4;
    })
    .toBe(true);
  await page.getByRole("radio", { name: "변화" }).check();
  await expectFill(page, FAKE_BACKGROUND);

  // 칠하지 않은 칸도 누를 수 있고, '그대로'라고 하지 않는다.
  await canvas(page).click({ position: { x: 200, y: 300 } });
  await expect(spot(page)).toContainText("확실함이 '높음'이 아니어서 변화를 판단하지 않습니다.");
  await expect(spot(page)).toContainText("황무지");
  await expect(spot(page)).not.toContainText("그대로");
  expectNoErrors(errors);
});

test("칸을 누르거나 단추를 누르면 값을 적고 테두리를 그린다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await open(page);
  await expect(spot(page)).toContainText("지도의 칸을 누르면 그 칸의 값을 적습니다.");

  await canvas(page).click({ position: { x: 300, y: 650 } });
  await expect(spot(page).locator("dd")).toHaveText(["황무지", "높음", "시가지", "그대로"]);
  // 고리와 테두리는 잉크 색이다.
  await expect
    .poll(async () => {
      const image = decodePng(await canvas(page).screenshot({ type: "png" }));
      let ink = 0;
      for (let y = 630; y < 670; y += 1) {
        for (let x = 280; x < 320; x += 1) if (isClose(image.pixel(x, y), hexToRgb("#1b262b"), 12)) ink += 1;
      }
      return ink;
    })
    .toBeGreaterThan(10);

  await page.reload();
  await expectMapState(page, "ready");
  await page.getByRole("button", { name: "지도 가운데 칸 보기" }).click();
  await expect(spot(page).locator("dd")).toHaveText(["황무지", "높음", "시가지", "그대로"]);

  await page.reload();
  await expectMapState(page, "ready");
  await canvas(page).focus();
  await page.keyboard.press("Enter");
  await expect(spot(page)).toContainText("황무지");
  expectNoErrors(errors);
});

test("옛 지도 그림과 기호 점을 켜고 끈다", async ({ page, context }) => {
  await serve(context, { trial: false });
  const errors = collectErrors(page);
  await open(page);

  await page.getByRole("checkbox", { name: "옛 지도 그림" }).check();
  await expect(page.getByText("그림과 칸이 수십 m 어긋나 보일 수 있습니다.")).toBeVisible();
  await page.getByRole("slider", { name: "옛 지도 그림 불투명도" }).fill("100");
  await expectFill(page, PICTURE_COLOR);
  await page.getByRole("checkbox", { name: "옛 지도 그림" }).uncheck();
  await expectFill(page, "#a94300");

  await page.getByRole("checkbox", { name: "기호 점 (줌 12부터 보임)" }).check();
  await expect(page.getByText("지금은 멀어서 기호 점이 보이지 않습니다.")).toBeVisible();
  // 지도 위의 단추와 출처 표기를 뺀 가운데에서 어두운 화소를 센다.
  const ink = async () => {
    const image = decodePng(await canvas(page).screenshot({ type: "png" }));
    let dark = 0;
    for (let y = Math.floor(image.height * 0.1); y < image.height * 0.9; y += 1) {
      for (let x = Math.floor(image.width * 0.08); x < image.width * 0.92; x += 1) {
        if (isClose(image.pixel(x, y), hexToRgb("#1b262b"), 60)) dark += 1;
      }
    }
    return dark;
  };
  const before = await ink();
  for (let step = 0; step < 3; step += 1) await page.locator(".maplibregl-ctrl-zoom-in").click();
  await expect(page.getByText("지금은 멀어서 기호 점이 보이지 않습니다.")).toBeHidden();
  await expect.poll(ink).toBeGreaterThan(before + 10);
  expectNoErrors(errors);
});

test("만들지 않았으면 명령을, 쓸 수 없으면 서버의 문장을 보인다", async ({ page, context }) => {
  await serve(context, { reply: "not_made" });
  const errors = collectErrors(page);
  await page.goto("/oldmap/");
  await expect(page.getByText("python -m chigis.oldmap")).toBeVisible();
  await expect(canvas(page)).toHaveCount(0);

  await context.unrouteAll({ behavior: "wait" });
  await serve(context, { reply: "broken" });
  await page.reload();
  await expect(page.getByText("시험용 안내: 옛 지도 결과를 다시 만들어 주세요.")).toBeVisible();
  expectNoErrors(errors);
});

for (const width of [360, 390, 768, 1024]) {
  test(`${width}px에서 두 언어 모두 옆으로 넘치지 않고 영어에는 한글이 남지 않는다`, async ({ page, context }) => {
    await page.setViewportSize({ width, height: 800 });
    await serve(context);
    const errors = collectErrors(page);
    await open(page);
    await page.getByRole("checkbox", { name: "기호 점 (줌 12부터 보임)" }).check();
    // "전체 보기"를 눌러도 칸 타일보다 멀어지지 않아, 가운데 칸을 그대로 고를 수 있다.
    await page.getByRole("button", { name: "경주시 전체 보기" }).click();
    await page.getByRole("button", { name: "지도 가운데 칸 보기" }).click();
    await expect(spot(page).locator("dd")).toHaveText(["황무지", "높음", "시가지", "그대로"]);
    await page.getByRole("button", { name: "혼동표" }).click();
    await page.getByRole("button", { name: "기호별 결과" }).click();
    expect(await overflow(page)).toBeLessThanOrEqual(0);

    await page.getByRole("switch").click();
    await expect(page.getByRole("heading", { level: 1, name: "Land use read from the 1936 map" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Selected cell" }).getByRole("status")).toContainText("Wasteland");
    for (const name of ["Change", "Present land", "Old land use"]) {
      await page.getByRole("radio", { name }).check();
      expect(await strayHangul(page)).toEqual([]);
    }
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    if (width >= 1024) expect(await tallerThanWindow(page)).toBeLessThanOrEqual(0);
    await expectOneLine(page.getByRole("button", { name: "Show the cell at map center" }));
    for (const name of ["Change", "Present land", "Old land use"]) {
      await expectOneLine(page.locator("label").filter({ has: page.getByRole("radio", { name }) }));
    }
    expectNoErrors(errors);
  });
}

test("지도와 옛 지도를 열 번 오가도 지도가 쌓이지 않고 콘솔에 오류와 경고가 없다", async ({ page, context }) => {
  test.setTimeout(150_000);
  await serveAnalysisFixtures(context as unknown as Page);
  await serve(context);
  const errors = collectErrors(page);
  const warnings: string[] = [];
  page.on("console", (message) => {
    // GPU 없이 그리는 환경에서 그림 읽기가 늦다는 드라이버의 알림은 앱의 것이 아니다.
    if (message.type() === "warning" && !/GPU stall|GL Driver Message/.test(message.text())) warnings.push(message.text());
  });
  await page.goto("/");
  const link = page.getByRole("group", { name: "과거 지도", exact: true }).getByRole("link", {
    name: "옛 지도에서 읽은 땅 쓰임",
  });

  for (let round = 0; round < 10; round += 1) {
    await expectMapState(page, "ready");
    await expect(canvas(page)).toHaveCount(1);
    await link.click();
    await expect(page).toHaveURL(/\/oldmap\/$/);
    await expectMapState(page, "ready");
    await expect(canvas(page)).toHaveCount(1);
    await page.getByRole("link", { name: "지도로 돌아가기" }).click();
    await expect(page).toHaveURL((url) => url.pathname === "/");
  }
  await expectMapState(page, "ready");

  await expect(canvas(page)).toHaveCount(1);
  expect(warnings).toEqual([]);
  expectNoErrors(errors);
});

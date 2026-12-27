/**
 * 옛 지도 위치 맞춤 `/georef/`. 위치 맞춤 결과, 다시 계산, 과거 지도 정보와 두 타일 묶음, 배경지도를
 * 시험용 자료(지어낸 값)로 대신한다. 타일은 방법마다 다른 단색 그림이며 옛 지도가 아니다.
 */
import { readFileSync } from "node:fs";
import { expect, test, type BrowserContext, type Page, type Route } from "@playwright/test";
import { makeFitResult, makeGeorefResult } from "../src/lib/georef/testing";
import { makeHistoryMap } from "../src/lib/histmap/testing";
import type { FitRequest } from "../src/lib/api/georef";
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
import { decodePng, hexToRgb, isClose, type Rgb } from "./png";

const NOW_COLOR = "#8a5a2b";
const TRIAL_COLOR = "#2b5a8a";
const RESULT = makeGeorefResult();
const HISTORY = makeHistoryMap();

type GeorefReply = "ready" | "not_made" | "broken";

interface Served {
  fits: FitRequest[];
}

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

async function serve(
  context: BrowserContext,
  { georef = "ready", fitFails = false }: { georef?: GeorefReply; fitFails?: boolean } = {},
): Promise<Served> {
  const served: Served = { fits: [] };
  const archives = {
    "/tiles/history.pmtiles": fakeHistoryArchive(NOW_COLOR, HISTORY.tiles.bounds),
    "/tiles/georef.pmtiles": fakeHistoryArchive(TRIAL_COLOR, RESULT.tiles.bounds),
  };
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: FAKE_STYLE }));
  await context.route(
    (url) => url.pathname === "/api/v1/features",
    (route) => route.fulfill({ json: { georef: "available", graph: "missing", oldmap: "missing", embedding: "missing" } }),
  );
  await context.route(
    (url) => url.pathname === "/api/v1/history-map",
    (route) => route.fulfill({ json: { available: true, map: HISTORY } }),
  );
  await context.route(
    (url) => url.pathname === "/api/v1/georef",
    (route) => {
      if (georef === "broken") {
        const error = { code: "data_not_ready", message: "시험용 안내: 맞춤 결과를 다시 만들어 주세요.", details: null };
        return route.fulfill({ status: 503, json: { error } });
      }
      const result = georef === "ready" ? RESULT : null;
      return route.fulfill({ json: { available: result !== null, result } });
    },
  );
  await context.route(
    (url) => url.pathname === "/api/v1/georef/fit",
    (route) => {
      const body = route.request().postDataJSON() as FitRequest;
      served.fits.push(body);
      if (fitFails) {
        const error = { code: "georef_target_too_far", message: "시험용 안내: 옮긴 자리가 너무 멉니다.", details: { point: 1 } };
        return route.fulfill({ status: 422, json: { error } });
      }
      return route.fulfill({ json: makeFitResult(body) });
    },
  );
  await context.route(
    (url) => url.pathname in archives,
    (route) => ranged(route, archives[new URL(route.request().url()).pathname as keyof typeof archives]),
  );
  return served;
}

async function open(page: Page): Promise<void> {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/georef/");
  await expectMapState(page, "ready");
}

/** 70% 불투명도의 타일을 가짜 바탕 위에 그린 색 */
function overBackground(fill: string): Rgb {
  const [top, base] = [hexToRgb(fill), hexToRgb(FAKE_BACKGROUND)];
  const mix = (a: number, b: number) => Math.round(a * 0.7 + b * 0.3);
  return { r: mix(top.r, base.r), g: mix(top.g, base.g), b: mix(top.b, base.b) };
}

/** 지도 가운데보다 조금 아래, 선과 점을 피해 가장 많은 색 */
async function colorAt(page: Page): Promise<Rgb> {
  const box = (await canvas(page).boundingBox())!;
  const [x, y] = [Math.floor(box.x + box.width * 0.5), Math.floor(box.y + box.height * 0.62)];
  const image = decodePng(await page.screenshot({ clip: { x: x - 8, y: y - 8, width: 16, height: 16 }, type: "png" }));
  const counts = new Map<string, { color: Rgb; count: number }>();
  for (let row = 0; row < image.height; row += 1) {
    for (let column = 0; column < image.width; column += 1) {
      const color = image.pixel(column, row);
      const key = `${color.r},${color.g},${color.b}`;
      counts.set(key, { color, count: (counts.get(key)?.count ?? 0) + 1 });
    }
  }
  return [...counts.values()].sort((a, b) => b.count - a.count)[0]!.color;
}

async function expectColor(page: Page, expected: Rgb): Promise<void> {
  await expect
    .poll(async () => colorAt(page).then((color) => (isClose(color, expected, 6) ? "맞음" : JSON.stringify(color))), {
      message: `지도 색 ${JSON.stringify(expected)}`,
    })
    .toBe("맞음");
}

async function startEditing(page: Page): Promise<void> {
  await page.getByRole("button", { name: "기준점 고치기" }).click();
  await page.getByRole("button", { name: "고치기 시작" }).click();
  await expect(page.getByRole("table", { name: "기준점 목록" })).toBeVisible();
}

const pointRow = (page: Page, number: number) =>
  page.getByRole("table", { name: "기준점 목록" }).getByRole("row").nth(number);

/** 지도 캔버스의 가운데(화면 좌표) */
async function middle(page: Page): Promise<{ x: number; y: number }> {
  const box = (await canvas(page).boundingBox())!;
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

function expectNoErrors(errors: ReturnType<typeof collectErrors>): void {
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
}

test("지도 화면의 과거 지도 묶음에서 같은 창으로 연다", async ({ page, context }) => {
  await serveAnalysisFixtures(context as unknown as Page);
  await serve(context);
  await page.goto("/");
  await expectMapState(page, "ready");
  const link = page.getByRole("group", { name: "과거 지도", exact: true }).getByRole("link", {
    name: "다른 맞춤 방법과 비교 (시험판)",
  });

  const errors = collectErrors(page);
  await link.click();

  await expect(page).toHaveURL(/\/georef\/$/);
  await expect(page).toHaveTitle("옛 지도 위치 맞춤 (시험판) · CHIGIS");
  await expect(page.getByRole("heading", { level: 1, name: "옛 지도 위치 맞춤 (시험판)" })).toBeVisible();
  await expect(page.getByText(RESULT.verification.statement)).toBeVisible();
  await expect(page.getByRole("table", { name: "따로 고른 봉우리에서 잰 오차" })).toBeVisible();
  expect(context.pages()).toHaveLength(1);
  expectNoErrors(errors);
});

test("맞춤 방법을 바꾸면 옛 지도 그림이 바뀌고, 끄면 바탕만 남는다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await open(page);

  await expect(page.getByRole("radio", { name: "지금 방식" })).toBeChecked();
  await expectColor(page, overBackground(NOW_COLOR));
  await page.getByRole("radio", { name: "자동 맞춤 시험판" }).check();
  await expectColor(page, overBackground(TRIAL_COLOR));
  await page.getByRole("radio", { name: "지금 방식" }).check();
  await expectColor(page, overBackground(NOW_COLOR));
  await page.getByRole("checkbox", { name: "옛 지도 그림" }).uncheck();
  await expectColor(page, hexToRgb(FAKE_BACKGROUND));
  expectNoErrors(errors);
});

test("점을 끄고 다시 계산하면 일곱 변환의 표가 나오고 고치면 오래된 결과가 된다", async ({ page, context }) => {
  const served = await serve(context);
  const errors = collectErrors(page);
  await open(page);
  await startEditing(page);
  await expect(page.getByText("켜진 점 4개 / 전체 6개")).toBeVisible();

  await page.getByRole("button", { name: "1번 점 끄기" }).click();
  await page.getByRole("button", { name: "다시 계산", exact: true }).click();
  const table = page.getByRole("table", { name: /다시 계산한 일곱 변환/ });
  await expect(table).toBeVisible();
  await expect(table.getByRole("row", { name: /얇은 판 스플라인/ })).toContainText("어긋남 가장 작음");
  await expect(table.getByRole("row", { name: /3차 다항식/ })).toContainText("기준점이 20곳 이상 필요합니다");
  expect(served.fits).toHaveLength(1);
  expect(served.fits[0]!.points).toHaveLength(3);
  await expect(page.getByText("다시 계산해도 옛 지도 그림은 바뀌지 않습니다")).toBeVisible();

  await page.getByRole("button", { name: "2번 점 끄기" }).click();
  await expect(page.getByText("오래된 결과")).toBeVisible();
  expectNoErrors(errors);
});

test("점을 끌어 옮기면 지도는 그대로이고 목록에 옮김이 붙는다", async ({ page, context }) => {
  const served = await serve(context);
  const errors = collectErrors(page);
  await open(page);
  await startEditing(page);
  await page.getByRole("button", { name: "1번 점 지도에서 보기" }).click();
  await expect(pointRow(page, 1)).toHaveAttribute("aria-current", "true");
  await page.waitForTimeout(500);

  const from = await middle(page);
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(from.x + 60, from.y, { steps: 5 });
  await page.mouse.up();
  await expect(pointRow(page, 1)).toContainText("옮김");

  await page.getByRole("button", { name: "다시 계산", exact: true }).click();
  await expect(page.getByRole("table", { name: /다시 계산한 일곱 변환/ })).toBeVisible();
  const [first] = served.fits[0]!.points;
  const original = RESULT.points.find((point) => point.id === "1-01-01")!;
  expect(first!.old).toEqual(original.old);
  // 지도가 함께 움직였다면 누른 곳의 좌표가 같아 옮겨지지 않았을 것이다.
  expect(first!.target[0]).toBeGreaterThan(original.target[0] + 0.0002);
  expect(Math.abs(first!.target[1] - original.target[1])).toBeLessThan(0.0001);

  await page.getByRole("button", { name: "되돌리기" }).click();
  await expect(pointRow(page, 1)).not.toContainText("옮김");
  expectNoErrors(errors);
});

test("멀리서 보면 점이 작아지지만 눌러서 값을 볼 수 있다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await open(page);
  await startEditing(page);
  // 1번 점을 지도 가운데에 두고 고치기를 끝낸 뒤, 줌 9 안팎까지 멀어진다(기준점 그림 0.35배).
  await page.getByRole("button", { name: "1번 점 지도에서 보기" }).click();
  await page.getByRole("button", { name: "고치기 끝내기" }).click();
  const zoomOut = page.getByRole("button", { name: "축소", exact: true });
  for (let step = 0; step < 7; step += 1) await zoomOut.click();
  await expect(page.locator(".maplibregl-ctrl-scale")).toContainText("km");
  await page.waitForTimeout(500);

  const at = await middle(page);
  await page.mouse.click(at.x + 6, at.y + 4);
  await expect(page.getByRole("status").filter({ hasText: "자동 기준점 1번" })).toBeVisible();
  expectNoErrors(errors);
});

test("두 단계로 더하고 다시 계산해 QGIS 파일을 내려받는다", async ({ page, context }) => {
  const served = await serve(context);
  const errors = collectErrors(page);
  await open(page);
  await startEditing(page);

  await page.getByRole("button", { name: "기준점 더하기" }).click();
  await expect(page.getByRole("status").filter({ hasText: "① 옛 지도에서" })).toBeVisible();
  const at = await middle(page);
  await page.mouse.click(at.x + 20, at.y + 20);
  await expect(page.getByRole("status").filter({ hasText: "② 그곳이" })).toBeVisible();
  await page.mouse.click(at.x + 80, at.y + 30);
  await expect(page.getByText("7번 점을 더했습니다.")).toBeVisible();
  await expect(pointRow(page, 7)).toContainText("더함");

  await page.getByRole("button", { name: "기준점 파일 내려받기" }).click();
  await expect(page.getByText("더한 기준점은 '다시 계산'을 누른 뒤에 내려받을 수 있습니다.")).toBeVisible();

  await page.getByRole("button", { name: "다시 계산", exact: true }).click();
  await expect(page.getByRole("table", { name: /다시 계산한 일곱 변환/ })).toBeVisible();
  expect(served.fits.at(-1)!.points).toHaveLength(5);
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "기준점 파일 내려받기" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("test-sheet-1.jpg.points");
  const lines = readFileSync(await download.path(), "utf-8").split("\n");
  expect(lines[0]).toBe("#CRS: EPSG:3857");
  expect(lines[1]).toBe("mapX,mapY,sourceX,sourceY,enable,dX,dY,residual");
  expect(lines.filter((line) => line !== "")).toHaveLength(2 + 7);
  // 더한 점(마지막 줄)은 다시 계산한 답의 화소에 반 화소를 더한 값이다.
  expect(lines[8]!.split(",").slice(2, 5)).toEqual(["2040.5", "-1540.5", "1"]);
  expectNoErrors(errors);
});

test("다시 계산이 422면 서버의 문장을 보이고 그 점을 고른다", async ({ page, context }) => {
  await serve(context, { fitFails: true });
  await open(page);
  await startEditing(page);
  await page.getByRole("button", { name: "다시 계산", exact: true }).click();
  await expect(page.getByText("시험용 안내: 옮긴 자리가 너무 멉니다.")).toBeVisible();
  await expect(pointRow(page, 2)).toHaveAttribute("aria-current", "true");
});

test("결과를 만들지 않았거나 쓸 수 없으면 그렇게 알린다", async ({ page, context }) => {
  await serve(context, { georef: "not_made" });
  const errors = collectErrors(page);
  await page.goto("/georef/");
  await expect(page.getByRole("note")).toContainText("자동 위치 맞춤 결과를 아직 만들지 않았습니다.");
  await expect(page.getByText("python -m chigis.georef")).toBeVisible();
  expectNoErrors(errors);

  await serve(context, { georef: "broken" });
  await page.reload();
  await expect(page.getByText("시험용 안내: 맞춤 결과를 다시 만들어 주세요.")).toBeVisible();
});

test("360px에서 지도가 위에 있고 옆으로 넘치지 않는다", async ({ page, context }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await serve(context);
  const errors = collectErrors(page);
  await open(page);
  const box = (await canvas(page).boundingBox())!;
  expect(box.width).toBeGreaterThan(340);
  expect(box.height).toBeGreaterThan(400);
  await expect(page.getByRole("heading", { level: 2, name: "판정" })).toBeAttached();
  expect(await overflow(page)).toBeLessThanOrEqual(0);

  await startEditing(page);
  await page.getByRole("button", { name: "다시 계산", exact: true }).click();
  await expect(page.getByRole("table", { name: /다시 계산한 일곱 변환/ })).toBeAttached();
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  expectNoErrors(errors);
});

test("지도를 보러 다녀와도 고친 점이 남고, 새로 고치면 처음으로 돌아간다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await open(page);
  await startEditing(page);
  await page.getByRole("button", { name: "1번 점 끄기" }).click();
  await expect(page.getByText("켜진 점 3개 / 전체 6개")).toBeVisible();

  await page.getByRole("link", { name: "지도로 돌아가기" }).click();
  await expect(page).toHaveURL((url) => url.pathname === "/");
  await page.goBack();
  await startEditing(page);
  await expect(page.getByText("켜진 점 3개 / 전체 6개")).toBeVisible();

  await page.reload();
  await startEditing(page);
  await expect(page.getByText("켜진 점 4개 / 전체 6개")).toBeVisible();
  expectNoErrors(errors);
});

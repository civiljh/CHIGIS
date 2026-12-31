import { expect, test, type Page, type Route } from "@playwright/test";
import { makeHistoryMap } from "../src/lib/histmap/testing";
import {
  FAKE_BACKGROUND,
  FALLBACK_BACKGROUND,
  canvas,
  collectErrors,
  coordinateText,
  expectMapState,
  serveAnalysisFixtures,
  serveNoAnalysis,
  useFakeBasemap,
} from "./helpers";
import { fakeHistoryArchive, type TileAddress } from "./history-tiles";
import { decodePng, hexToRgb, isClose, type Rgb } from "./png";

// 과거 지도 응답과 타일을 시험용으로 대신한다. 옛 지도 그림은 쓰지 않는다.
const TILE_COLOR = "#8a5a2b";
/** analysis.spec.ts의 등급 색 "매우 높음" */
const RISK_TOP = "#82241e";
const ATTRIBUTION = "스탠퍼드대학교 도서관 (원자료: 조선총독부·육지측량부)";
const HISTORY = makeHistoryMap({ attribution: [ATTRIBUTION] });

function blend(fill: string | Rgb, under: string | Rgb, alpha: number): Rgb {
  const top = typeof fill === "string" ? hexToRgb(fill) : fill;
  const base = typeof under === "string" ? hexToRgb(under) : under;
  const mix = (a: number, b: number) => Math.round(a * alpha + b * (1 - alpha));
  return { r: mix(top.r, base.r), g: mix(top.g, base.g), b: mix(top.b, base.b) };
}

/** 과거 지도를 처음 불투명도(70%)로 바탕 위에 그린 색 */
const overBackground = blend(TILE_COLOR, FAKE_BACKGROUND, 0.7);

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

interface History {
  /** 타일 파일 요청 수 */
  requests: () => number;
  setTiles: (ok: boolean) => void;
  setHoles: (holes: readonly TileAddress[]) => void;
}

/** `serveAnalysisFixtures`보다 뒤에 등록해야 그 `/tiles/` 응답보다 앞선다. */
async function serveHistory(page: Page): Promise<History> {
  let requests = 0;
  let ok = true;
  let archive = fakeHistoryArchive(TILE_COLOR, HISTORY.tiles.bounds);
  await page.route(
    (url) => url.pathname === "/api/v1/history-map",
    (route) => route.fulfill({ json: { available: true, map: HISTORY } }),
  );
  await page.route(
    (url) => url.pathname === "/tiles/history.pmtiles",
    (route) => {
      requests += 1;
      return ok ? ranged(route, archive) : route.fulfill({ status: 500 });
    },
  );
  return {
    requests: () => requests,
    setTiles: (value) => (ok = value),
    setHoles: (holes) => (archive = fakeHistoryArchive(TILE_COLOR, HISTORY.tiles.bounds, holes)),
  };
}

/** 지도 캔버스 위의 점(가로, 세로 비율) */
async function spot(page: Page, fx: number, fy: number): Promise<{ x: number; y: number }> {
  const box = (await canvas(page).boundingBox())!;
  return { x: Math.floor(box.x + box.width * fx), y: Math.floor(box.y + box.height * fy) };
}

/** 그 점 둘레에서 가장 많은 색. 선이나 점무늬를 피한다. */
async function colorAt(page: Page, fx = 0.5, fy = 0.6): Promise<Rgb> {
  const { x, y } = await spot(page, fx, fy);
  const image = decodePng(await page.screenshot({ clip: { x: x - 6, y: y - 6, width: 12, height: 12 }, type: "png" }));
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

async function expectColor(page: Page, expected: Rgb | string, fx = 0.5, fy = 0.6): Promise<void> {
  const wanted = typeof expected === "string" ? hexToRgb(expected) : expected;
  await expect
    .poll(async () => colorAt(page, fx, fy).then((color) => (isClose(color, wanted, 6) ? "맞음" : JSON.stringify(color))), {
      message: `지도 색 ${JSON.stringify(wanted)}`,
      timeout: 15_000,
    })
    .toBe("맞음");
}

const group = (page: Page) => page.getByRole("group", { name: "과거 지도", exact: true });
const toggle = (page: Page) => group(page).getByRole("checkbox");
const opacity = (page: Page) => page.getByRole("slider", { name: "과거 지도 불투명도" });
const attribution = (page: Page) => page.locator(".maplibregl-ctrl-attrib");

async function open(page: Page): Promise<void> {
  await page.goto("/");
  await expectMapState(page, "ready");
}

test.describe("과거 지도 겹쳐 보기", () => {
  test("1. 켜면 지도 색과 출처가 바뀌고, 불투명도와 배경지도를 바꿔도 남으며, 끄면 타일을 받지 않는다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveNoAnalysis(page);
    const history = await serveHistory(page);
    await useFakeBasemap(page);
    await open(page);

    await expect(toggle(page)).not.toBeChecked();
    await expect(group(page)).toContainText("1901–1903년에 고친 1:25,000 시험 지형도");
    await expectColor(page, FAKE_BACKGROUND);
    // 표기할 출처가 없으면 MapLibre는 표기 칸을 숨긴다(안의 글자는 남을 수 있다).
    await expect(attribution(page)).toBeHidden();
    expect(history.requests()).toBe(0);

    await toggle(page).check();
    await expectColor(page, overBackground);
    await expect(attribution(page)).toBeVisible();
    await expect(attribution(page)).toContainText(ATTRIBUTION);

    await opacity(page).fill("0");
    await expectColor(page, FAKE_BACKGROUND);
    await opacity(page).fill("100");
    await expectColor(page, TILE_COLOR);
    await opacity(page).fill("70");

    await page.getByRole("radio", { name: /배경 없음/ }).check();
    await expectColor(page, blend(TILE_COLOR, FALLBACK_BACKGROUND, 0.7));
    await page.getByRole("radio", { name: /일반 지도/ }).check();
    await expectColor(page, overBackground);

    // 빠르게 껐다 켜도 오류가 없다.
    for (let i = 0; i < 3; i += 1) {
      await toggle(page).uncheck();
      await toggle(page).check();
    }
    await expectColor(page, overBackground);

    await toggle(page).uncheck();
    await expectColor(page, FAKE_BACKGROUND);
    await expect(attribution(page)).toBeHidden();
    const before = history.requests();
    await page.getByRole("button", { name: "확대", exact: true }).click();
    await page.waitForTimeout(1500);
    expect(history.requests()).toBe(before);
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("2. 분석 격자는 과거 지도 위에 칠해지고, 격자를 눌러 상세를 본다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveAnalysisFixtures(page);
    await serveHistory(page);
    await useFakeBasemap(page);
    await open(page);
    await expectColor(page, blend(RISK_TOP, FAKE_BACKGROUND, 0.72));

    await toggle(page).check();

    // 과거 지도가 격자 위에 있으면 다른 색이 된다.
    await expectColor(page, blend(RISK_TOP, overBackground, 0.72));
    await expect(group(page)).toContainText("분석 결과가 과거 지도를 가립니다.");

    const point = await spot(page, 0.5, 0.6);
    await page.mouse.click(point.x, point.y);
    await expect(page.getByRole("complementary", { name: "선택한 격자" })).toContainText("종합 위험도");

    await page.getByRole("radio", { name: "표시 안 함", exact: true }).check();
    await expect(group(page)).not.toContainText("가립니다");
    await expectColor(page, overBackground);
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("3. 타일을 받지 못하면 묶음에 알리고, 다시 받으면 그려진다. 배경지도 실패로 보지 않는다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveNoAnalysis(page);
    const history = await serveHistory(page);
    history.setTiles(false);
    await useFakeBasemap(page);
    await open(page);

    await toggle(page).check();
    await expect(group(page)).toContainText("과거 지도의 일부를 받지 못했습니다.");
    await expectMapState(page, "ready");
    await expectColor(page, FAKE_BACKGROUND);

    history.setTiles(true);
    await page.getByRole("button", { name: "과거 지도 다시 받기" }).click();
    await expectColor(page, overBackground);
    await expect(group(page)).not.toContainText("받지 못했습니다");
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("4. 파일에 없는 타일은 알림 없이 비워 둔다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveNoAnalysis(page);
    const history = await serveHistory(page);
    await useFakeBasemap(page);
    await open(page);

    // 화면 오른쪽 점이 든 타일을 찾아 비운다. 줌은 두 점의 경도 차이로 셈한다.
    const lonLatAt = async (fx: number) => {
      const point = await spot(page, fx, 0.6);
      const before = await coordinateText(page).innerText();
      await page.mouse.move(point.x, point.y);
      await expect.poll(() => coordinateText(page).innerText()).not.toBe(before);
      const match = /경도 (\d+\.\d+)\s+위도 (\d+\.\d+)/.exec(await coordinateText(page).innerText())!;
      return { x: point.x, lon: Number(match[1]), lat: Number(match[2]) };
    };
    const middle = await lonLatAt(0.5);
    const right = await lonLatAt(0.8);
    const zoom = Math.round(Math.log2((360 * (right.x - middle.x)) / (512 * (right.lon - middle.lon))));
    const tileOf = (z: number, lon: number, lat: number): TileAddress => {
      const radians = (lat * Math.PI) / 180;
      const y = (1 - Math.log(Math.tan(radians) + 1 / Math.cos(radians)) / Math.PI) / 2;
      return [z, Math.floor(((lon + 180) / 360) * 2 ** z), Math.floor(y * 2 ** z)];
    };
    const hole = tileOf(zoom, right.lon, right.lat);
    expect(hole).not.toEqual(tileOf(zoom, middle.lon, middle.lat));
    history.setHoles([hole]);

    await toggle(page).check();

    await expectColor(page, overBackground, 0.5);
    await expectColor(page, FAKE_BACKGROUND, 0.8);
    await expect(group(page)).not.toContainText("받지 못했습니다");
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("5. 만들지 않았으면 과거 지도 묶음이 없다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveNoAnalysis(page);
    await page.route(
      (url) => url.pathname === "/api/v1/history-map",
      (route) => route.fulfill({ json: { available: false, map: null } }),
    );
    await useFakeBasemap(page);
    const answered = page.waitForResponse((response) => response.url().endsWith("/api/v1/history-map"));
    await open(page);
    await answered;

    await expect(page.getByRole("group", { name: "배경지도" })).toBeVisible();
    await expect(group(page)).toHaveCount(0);
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("6. 360px에서 과거 지도 묶음에는 단추가 없고, '정보'의 과거 지도 설명이 넘치지 않는다", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await serveAnalysisFixtures(page);
    await serveHistory(page);
    await useFakeBasemap(page);
    await open(page);
    const overflowOf = (panelId: string) =>
      page.evaluate((id) => {
        const panel = document.querySelector(`#panel-${id} > div:last-child`)!;
        const root = document.documentElement;
        return [root.scrollWidth - root.clientWidth, panel.scrollWidth - panel.clientWidth];
      }, panelId);

    await page.getByRole("button", { name: "레이어", exact: true }).click();
    await toggle(page).check();
    await expect(group(page).getByRole("button")).toHaveCount(0);
    expect(await overflowOf("layers")).toEqual([0, 0]);

    await page.getByRole("button", { name: "정보", exact: true }).click();
    const info = page.getByRole("complementary", { name: "정보", exact: true });
    await info.getByRole("button", { name: "지도 정보", exact: true }).click();

    const heading = info.getByRole("heading", { level: 4, name: "과거 지도(옛 지형도)" });
    await expect(heading).toBeInViewport({ ratio: 1 });
    await expect(info.getByRole("link", { name: "시험갑 원본 보기" })).toBeVisible();
    await expect(info.getByText("이 지도를 보여 주는 것은 식민지 통치 기관이나 그 정책을 지지한다는 뜻이 아닙니다.")).toBeVisible();
    await expect(page.getByRole("complementary", { name: "레이어" })).toBeHidden();
    expect(await overflowOf("info")).toEqual([0, 0]);
  });
});

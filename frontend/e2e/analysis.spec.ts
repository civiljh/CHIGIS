import { expect, test, type Locator, type Page } from "@playwright/test";
import {
  BASEMAP_HOST,
  FAKE_BACKGROUND,
  FAKE_STYLE,
  FALLBACK_BACKGROUND,
  FIXTURE_CELLS,
  FIXTURE_META,
  canvas,
  centerOf,
  collectErrors,
  coordinateText,
  expectMapState,
  fixtureCell,
  mapContainer,
  serveAnalysisFixtures,
} from "./helpers";
import { makeCell } from "../src/test-utils/api-fixtures";
import { decodePng, hexToRgb, isClose, type Rgb } from "./png";

const RISK = ["#f9c79d", "#f29a67", "#e16639", "#b93c27", "#82241e"];
const CONFIDENCE = ["#afdbe9", "#77bfd7", "#419dbf", "#1c779d", "#0d5073"];
const UNCERTAINTY = ["#eec3e4", "#da9ad0", "#bf6fba", "#98499b", "#6a2c72"];
const ACCENT = hexToRgb("#0a6652");

/** 범례는 색을 실제 배경지도의 땅과 숲의 가운데 색 위에 섞으므로, 그 색을 바탕으로 한 가짜 배경지도 */
const BACKDROP_STYLE = {
  ...FAKE_STYLE,
  layers: [{ id: "background", type: "background", paint: { "background-color": "#e7eae6" } }],
};

/** 지표마다 색이 다른 격자(화면 가운데 아래) */
const SAMPLE = fixtureCell(4, 2);
const sample = centerOf(SAMPLE);
const water = (() => {
  const [west, south, east, north] = FIXTURE_CELLS.excluded[0]!;
  return { lon: (west + east) / 2, lat: (south + north) / 2 };
})();

/** 불투명도 0.72로 바탕 위에 칠한 색 */
function blend(fill: string | Rgb, under: string, alpha = 0.72): Rgb {
  const top = typeof fill === "string" ? hexToRgb(fill) : fill;
  const base = hexToRgb(under);
  const mix = (a: number, b: number) => Math.round(a * alpha + b * (1 - alpha));
  return { r: mix(top.r, base.r), g: mix(top.g, base.g), b: mix(top.b, base.b) };
}

function between(from: string, to: string, t: number): Rgb {
  const a = hexToRgb(from);
  const b = hexToRgb(to);
  const mix = (x: number, y: number) => Math.round(x + (y - x) * t);
  return { r: mix(a.r, b.r), g: mix(a.g, b.g), b: mix(a.b, b.b) };
}

async function cursor(page: Page, x: number, y: number, previous: string): Promise<{ text: string; lon: number; lat: number }> {
  await page.mouse.move(x, y);
  const readout = coordinateText(page);
  await expect(readout).toContainText("커서");
  await expect(readout).not.toHaveText(previous, { useInnerText: true });
  const text = await readout.innerText();
  const match = /경도 (\d+\.\d+)\s+위도 (\d+\.\d+)/.exec(text)!;
  return { text, lon: Number(match[1]), lat: Number(match[2]) };
}

const mercator = (lat: number): number => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

/** 좌표의 화면 위치. 상태 표시줄의 커서 좌표 두 곳으로 구한다(지도 크기가 바뀌면 다시 구한다). */
async function screenPoint(page: Page, lon: number, lat: number): Promise<{ x: number; y: number }> {
  const box = (await canvas(page).boundingBox())!;
  const p = { x: box.x + box.width * 0.3, y: box.y + box.height * 0.4 };
  const q = { x: box.x + box.width * 0.7, y: box.y + box.height * 0.7 };
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  const start = await coordinateText(page).innerText();
  const a = await cursor(page, p.x, p.y, start);
  const b = await cursor(page, q.x, q.y, a.text);
  return {
    x: p.x + ((lon - a.lon) * (q.x - p.x)) / (b.lon - a.lon),
    y: p.y + ((mercator(lat) - mercator(a.lat)) * (q.y - p.y)) / (mercator(b.lat) - mercator(a.lat)),
  };
}

async function region(page: Page, point: { x: number; y: number }, size: number) {
  const clip = { x: Math.round(point.x - size / 2), y: Math.round(point.y - size / 2), width: size, height: size };
  return decodePng(await page.screenshot({ clip, type: "png" }));
}

/** 그 자리에서 가장 많은 색 */
async function dominant(page: Page, point: { x: number; y: number }, size = 12): Promise<Rgb> {
  const image = await region(page, point, size);
  const counts = new Map<string, { color: Rgb; count: number }>();
  for (let y = 0; y < image.height; y += 1) {
    for (let x = 0; x < image.width; x += 1) {
      const color = image.pixel(x, y);
      const key = `${color.r},${color.g},${color.b}`;
      const entry = counts.get(key) ?? { color, count: 0 };
      entry.count += 1;
      counts.set(key, entry);
    }
  }
  return [...counts.values()].sort((a, b) => b.count - a.count)[0]!.color;
}

async function expectColor(page: Page, point: { x: number; y: number }, expected: Rgb): Promise<void> {
  await expect
    .poll(async () => dominant(page, point).then((color) => (isClose(color, expected, 6) ? "맞음" : JSON.stringify(color))), {
      timeout: 15_000,
      message: `지도 색 ${JSON.stringify(expected)}`,
    })
    .toBe("맞음");
}

/** 바탕색과 뚜렷이 다른 화소의 수(점무늬를 센다) */
async function contrasting(page: Page, point: { x: number; y: number }, size = 24): Promise<number> {
  const base = await dominant(page, point, size);
  const image = await region(page, point, size);
  let count = 0;
  for (let y = 0; y < image.height; y += 1) {
    for (let x = 0; x < image.width; x += 1) if (!isClose(image.pixel(x, y), base, 12)) count += 1;
  }
  return count;
}

async function hasColorNear(page: Page, point: { x: number; y: number }, color: Rgb, size = 8): Promise<boolean> {
  const image = await region(page, point, size);
  for (let y = 0; y < image.height; y += 1) {
    for (let x = 0; x < image.width; x += 1) if (isClose(image.pixel(x, y), color, 24)) return true;
  }
  return false;
}

/** 선택 테두리: 고른 격자의 왼쪽 변 */
async function outline(page: Page, cell: { bounds: readonly number[] }): Promise<{ x: number; y: number }> {
  const [west, south, , north] = cell.bounds as [number, number, number, number];
  return screenPoint(page, west, (south + north) / 2);
}

async function tabTo(page: Page, target: Locator): Promise<void> {
  for (let i = 0; i < 40; i += 1) {
    await page.keyboard.press("Tab");
    if (await target.evaluate((element) => element === document.activeElement)) return;
  }
  throw new Error("Tab으로 닿지 않습니다.");
}

async function openMap(page: Page, style: object = FAKE_STYLE): Promise<void> {
  await page.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: style }));
  await page.goto("/");
  await expectMapState(page, "ready");
}

/** 상태 표시줄의 커서 좌표·값과, 그 좌표에 있는 시험용 격자의 위험도 */
async function pointerReadout(page: Page) {
  const text = await page.getByRole("contentinfo").innerText();
  const at = /커서\s+경도 (\d+\.\d+)\s+위도 (\d+\.\d+)/.exec(text);
  if (!at) throw new Error(`커서 좌표가 없습니다: ${text}`);
  const lon = Number(at[1]);
  const lat = Number(at[2]);
  const value = /종합 위험도 (\d+)/.exec(text);
  const cell = FIXTURE_CELLS.cells.find(
    ({ bounds: [west, south, east, north] }) => lon >= west && lon < east && lat >= south && lat < north,
  );
  return { lon, value: value ? Number(value[1]) : null, expected: cell ? cell.values.risk : null };
}

/** 화면에 그려진 색 칸의 색(가장자리 선을 뺀 가운데) */
async function swatchColor(page: Page, swatch: Locator): Promise<Rgb> {
  await swatch.scrollIntoViewIfNeeded();
  const box = (await swatch.boundingBox())!;
  return dominant(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 }, 6);
}

const layersPanel = (page: Page) => page.getByRole("complementary", { name: "레이어" });
const cellPanel = (page: Page) => page.getByRole("complementary", { name: "선택한 격자" });
const view = (page: Page, name: string) => layersPanel(page).getByRole("radio", { name, exact: true });

test.describe("분석 결과 지도", () => {
  test("1. 처음 열면 종합 위험도와 다섯 등급 범례, 시뮬레이션 표시가 있고 격자를 읽을 수 있다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveAnalysisFixtures(page);
    await openMap(page);

    await expect(view(page, "종합 위험도")).toBeChecked();
    const legend = page.getByRole("list", { name: "종합 위험도 범례" });
    await expect(legend.getByRole("listitem")).toHaveText([
      "매우 높음95 이상 · 상위 5%",
      "높음85–95",
      "보통65–85",
      "낮음35–65",
      "매우 낮음35 미만",
      "분석하지 않음(수면)",
    ]);
    await expect(page.getByTestId("data-status")).toHaveText("시뮬레이션 데이터");
    await expect(page.getByRole("contentinfo")).toContainText("분석 E2E-0000000001 · 2026. 12. 20.");
    await expect(page.locator(".maplibregl-ctrl-attrib")).toContainText("국가유산청");

    const point = await screenPoint(page, sample.lon, sample.lat);
    await expectColor(page, point, blend(RISK[4]!, FAKE_BACKGROUND));
    await page.mouse.move(point.x, point.y);
    await expect(page.getByRole("contentinfo")).toContainText("종합 위험도 97 매우 높음");
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("2. 지표와 유형을 바꾸면 범례, 설명, 지도 색이 바뀐다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveAnalysisFixtures(page);
    await openMap(page);
    const point = await screenPoint(page, sample.lon, sample.lat);
    const panel = layersPanel(page);

    await view(page, "데이터 신뢰도").check();
    await expect(page.getByRole("list", { name: "데이터 신뢰도 범례" })).toBeVisible();
    await expect(panel).toContainText("얼마나 갖춰지고 충실한지 나타냅니다");
    await expectColor(page, point, blend(CONFIDENCE[3]!, FAKE_BACKGROUND));

    await view(page, "예측 불확실성").check();
    await expect(panel).toContainText("순위가 흔들리는 정도입니다");
    await expectColor(page, point, blend(UNCERTAINTY[3]!, FAKE_BACKGROUND));

    await panel.getByRole("combobox", { name: "유산 유형" }).selectOption("tomb");
    await expect(view(page, "유형별 위험도")).toBeChecked();
    await expect(page.getByRole("list", { name: "고분·묘 위험도 범례" })).toBeVisible();
    await expectColor(page, point, blend(RISK[1]!, FAKE_BACKGROUND));

    await panel.getByRole("combobox", { name: "유산 유형" }).selectOption("living");
    await expectColor(page, point, blend(RISK[3]!, FAKE_BACKGROUND));

    await view(page, "환경 유사도만").check();
    await expect(panel).toContainText("지정유산이 있는 곳과 얼마나 닮았는지 본 순위입니다");
    await expectColor(page, point, blend(RISK[2]!, FAKE_BACKGROUND));

    // 연속: 등급의 가운데 값(50, 75) 사이를 잇는다. 환경 유사도 70
    await panel.getByRole("button", { name: "연속" }).click();
    await expectColor(page, point, blend(between(RISK[1]!, RISK[2]!, (70 - 50) / 25), FAKE_BACKGROUND));

    await view(page, "표시 안 함").check();
    await expectColor(page, point, hexToRgb(FAKE_BACKGROUND));
    expect(errors.consoleErrors).toEqual([]);
  });

  test("3. 격자를 누르면 세 지표를 따로 보이고, 수면은 안내로 알린다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveAnalysisFixtures(page);
    await openMap(page);

    const point = await screenPoint(page, sample.lon, sample.lat);
    await page.mouse.click(point.x, point.y);

    const panel = cellPanel(page);
    await expect(panel).toBeVisible();
    await expect(panel).toContainText(SAMPLE.cell_id);
    await expect(panel.getByRole("group", { name: "종합 위험도" })).toContainText("97.0");
    await expect(panel.getByRole("group", { name: "종합 위험도" })).toContainText("매우 높음");
    await expect(panel.getByRole("group", { name: "데이터 신뢰도" })).toContainText("70.0");
    await expect(panel.getByRole("group", { name: "예측 불확실성" })).toContainText("25.0");
    await expect.poll(async () => hasColorNear(page, await outline(page, SAMPLE), ACCENT)).toBe(true);

    const wet = await screenPoint(page, water.lon, water.lat);
    await page.mouse.click(wet.x, wet.y);
    await expect(panel).toContainText("수면이라 분석하지 않은 위치입니다.");
    await expect(panel.getByRole("button", { name: "다시 시도" })).toHaveCount(0);
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("3-2. 알려진 유산에서 먼 격자만 종합 위험도 옆에 '근거 부족'을 보인다", async ({ page }) => {
    await serveAnalysisFixtures(page);
    await openMap(page);
    const point = await screenPoint(page, sample.lon, sample.lat);
    await page.mouse.click(point.x, point.y);

    const risk = cellPanel(page).getByRole("group", { name: "종합 위험도" });
    await expect(risk).toContainText("97.0");
    await expect(cellPanel(page).getByText("근거 부족", { exact: true })).toHaveCount(0);

    // 나중에 등록한 응답이 먼저 답한다. 다음에 고르는 격자는 알려진 유산에서 먼 격자로 답한다.
    const warnings = [{ code: "far_from_known_sites", message: "시험용: 3km 안에 알려진 유산이 없습니다." }];
    await page.route(
      (url) => url.pathname === "/api/v1/cells/at",
      (route) => route.fulfill({ json: makeCell({ warnings }) }),
    );
    const other = centerOf(fixtureCell(3, 2));
    const next = await screenPoint(page, other.lon, other.lat);
    await page.mouse.click(next.x, next.y);

    await expect(risk.getByText("근거 부족", { exact: true })).toBeVisible();
    await expect(risk).toContainText("87.2");
    await expect(cellPanel(page).getByText("근거 부족", { exact: true })).toHaveCount(1);
  });

  test("4. 배경 없음으로 바꿔도 격자와 선택이 남는다", async ({ page }) => {
    await serveAnalysisFixtures(page);
    await openMap(page);
    const first = await screenPoint(page, sample.lon, sample.lat);
    await page.mouse.click(first.x, first.y);
    await expect(cellPanel(page)).toContainText(SAMPLE.cell_id);

    await page.getByRole("radio", { name: /배경 없음/ }).check();
    await expectMapState(page, "ready");

    const point = await screenPoint(page, sample.lon, sample.lat);
    await expectColor(page, point, blend(RISK[4]!, FALLBACK_BACKGROUND));
    await expect.poll(async () => hasColorNear(page, await outline(page, SAMPLE), ACCENT)).toBe(true);
    await expect(cellPanel(page)).toContainText(SAMPLE.cell_id);
  });

  test("5. 키보드만으로 지표를 바꾸고 격자를 고르고 패널을 닫는다", async ({ page }) => {
    await serveAnalysisFixtures(page);
    await openMap(page);
    const centerCell = fixtureCell(4, 3);

    await tabTo(page, view(page, "종합 위험도"));
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await expect(view(page, "데이터 신뢰도")).toBeChecked();

    await tabTo(page, canvas(page));
    await expect(page.locator("[data-crosshair]")).toBeVisible();
    await page.keyboard.press("Enter");
    const panel = cellPanel(page);
    await expect(panel).toContainText(centerCell.cell_id);

    await tabTo(page, panel.getByRole("button", { name: "닫기" }));
    await page.keyboard.press("Enter");
    await expect(panel).toBeHidden();
    await expect(canvas(page)).toBeFocused();

    await page.keyboard.press("Enter");
    await expect(panel).toBeVisible();
    await tabTo(page, panel.getByRole("button", { name: "선택 해제" }));
    await page.keyboard.press("Escape");
    await expect(panel).toBeHidden();
    await expect(canvas(page)).toBeFocused();
    await expect.poll(async () => hasColorNear(page, await outline(page, centerCell), ACCENT)).toBe(true);

    // 지도에서 Esc: 선택을 푼다
    await page.locator("canvas.maplibregl-canvas").focus();
    await page.keyboard.press("Escape");
    await expect.poll(async () => hasColorNear(page, await outline(page, centerCell), ACCENT)).toBe(false);
  });

  test("6. 분석 결과가 없거나 받지 못하면 알리고, 지도는 그대로 쓴다", async ({ page }) => {
    const fixtures = await serveAnalysisFixtures(page, "not_ready");
    await openMap(page);
    await expect(layersPanel(page)).toContainText("분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.");
    await expect(page.getByRole("radio", { name: /일반 지도/ })).toBeEnabled();
    await expect(page.getByRole("button", { name: /다시 시도/ })).toHaveCount(0);

    fixtures.setMeta("offline");
    await page.reload();
    await expectMapState(page, "ready");
    await expect(layersPanel(page)).toContainText("분석 정보를 불러오지 못했습니다.");

    fixtures.setMeta("ready");
    fixtures.setTiles(false);
    await page.getByRole("button", { name: "분석 정보 다시 시도" }).click();
    await expect(page.getByRole("list", { name: "종합 위험도 범례" })).toBeVisible();
    await expect(page.getByText("지도 자료의 일부를 받지 못했습니다.")).toBeVisible();
    // 분석 타일 실패는 배경지도 실패가 아니다.
    await expectMapState(page, "ready");
    await expect(page.getByText("배경지도 서버에 연결할 수 없어", { exact: false })).toHaveCount(0);

    fixtures.setTiles(true);
    await page.getByRole("button", { name: "다시 받기" }).click();
    await expect(page.getByText("지도 자료의 일부를 받지 못했습니다.")).toHaveCount(0);
    const point = await screenPoint(page, sample.lon, sample.lat);
    await expectColor(page, point, blend(RISK[4]!, FAKE_BACKGROUND));
  });

  test("7. 390×844에서 레이어 패널과 요약을 쓸 수 있다", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await serveAnalysisFixtures(page);
    await openMap(page);
    await expect(page.getByTestId("data-status")).toBeVisible();

    await page.getByRole("button", { name: "레이어" }).click();
    await view(page, "예측 불확실성").check();
    await expect(page.getByRole("list", { name: "예측 불확실성 범례" })).toBeVisible();
    await layersPanel(page).getByRole("button", { name: "닫기" }).click();

    const point = await screenPoint(page, sample.lon, sample.lat);
    await page.mouse.click(point.x, point.y);
    const panel = cellPanel(page);
    await expect(panel).toBeVisible();
    await expect(panel.getByRole("heading", { level: 2 })).toBeFocused();
    for (const name of ["종합 위험도", "데이터 신뢰도", "예측 불확실성"]) {
      await expect(panel.getByRole("group", { name })).toBeAttached();
    }
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBe(0);
    await panel.getByRole("button", { name: "닫기" }).click();
    await expect(panel).toBeHidden();
  });

  test("8. 색각 이상에서도 신뢰도와 불확실성을 점무늬로 구별한다(저배율 포함)", async ({ page, browser }, testInfo) => {
    await serveAnalysisFixtures(page);
    await openMap(page);
    const cdp = await page.context().newCDPSession(page);
    const shots: { label: string; png: Buffer }[] = [];
    const sizes: number[] = [];

    for (const zoomedOut of [false, true]) {
      if (zoomedOut) {
        const zoomOut = page.getByRole("button", { name: "축소" });
        await zoomOut.click();
        await zoomOut.click();
        await page.waitForTimeout(1500);
      }
      const point = await screenPoint(page, sample.lon, sample.lat);
      const size = zoomedOut ? 16 : 24;
      sizes.push(size);
      for (const vision of ["none", "deuteranopia", "protanopia"] as const) {
        await cdp.send("Emulation.setEmulatedVisionDeficiency", { type: vision });
        for (const name of ["데이터 신뢰도", "예측 불확실성"]) {
          await view(page, name).check();
          await page.mouse.move(0, 0);
          if (name === "예측 불확실성") {
            await expect.poll(() => contrasting(page, point, size), { timeout: 15_000 }).toBeGreaterThan(size);
          } else {
            await expect.poll(() => contrasting(page, point, size), { timeout: 15_000 }).toBe(0);
          }
          const clip = { x: point.x - 70, y: point.y - 70, width: 140, height: 140 };
          shots.push({ label: `${name} · ${vision}${zoomedOut ? " · 저배율" : ""}`, png: await page.screenshot({ clip }) });
        }
      }
    }
    await cdp.send("Emulation.setEmulatedVisionDeficiency", { type: "none" });

    // 두 지표를 나란히 놓은 비교 그림
    const sheet = await browser.newPage({ viewport: { width: 420, height: 1100 } });
    const figures = shots
      .map(({ label, png }) => `<figure style="margin:8px"><img src="data:image/png;base64,${png.toString("base64")}" style="width:180px;height:180px;image-rendering:pixelated"><figcaption style="font:12px sans-serif">${label}</figcaption></figure>`)
      .join("");
    await sheet.setContent(`<body style="margin:0;display:grid;grid-template-columns:1fr 1fr">${figures}</body>`);
    const path = testInfo.outputPath("confidence-vs-uncertainty.png");
    await sheet.screenshot({ path, fullPage: true });
    await testInfo.attach("confidence-vs-uncertainty", { path, contentType: "image/png" });
    await sheet.close();
    expect(await mapContainer(page).getAttribute("data-map-state")).toBe("ready");
  });

  test("9. 패널이 열리고 닫혀 지도 칸이 바뀌어도 커서 좌표와 값이 마우스 자리를 가리킨다", async ({ page }) => {
    await page.setViewportSize({ width: 1100, height: 720 });
    await serveAnalysisFixtures(page);
    await openMap(page);
    await expect(page.getByRole("list", { name: "종합 위험도 범례" })).toBeVisible();
    const width = async () => (await canvas(page).boundingBox())!.width;
    // 마우스는 그대로인데 지도 칸이 바뀌면, 좌표가 그만큼 달라지고 값은 그 좌표의 값이어야 한다.
    const expectShifted = async (lon: number) => {
      await expect(async () => {
        const now = await pointerReadout(page);
        expect(now.value).toBe(now.expected);
        expect(now.value).not.toBeNull();
        expect(Math.abs(now.lon - lon)).toBeGreaterThan(0.05);
      }).toPass({ timeout: 5_000 });
      return pointerReadout(page);
    };
    // 1px 옮겨 새로 구한 좌표와 거의 같아야, 좌표가 마우스 자리를 가리킨 것이다.
    const expectUnderMouse = async (x: number, lon: number) => {
      await page.mouse.move(x, 380);
      await expect.poll(async () => (await pointerReadout(page)).lon).not.toBe(lon);
      expect(Math.abs((await pointerReadout(page)).lon - lon)).toBeLessThan(0.003);
    };
    // 격자가 그려진 뒤에 시작한다. 마우스를 올려 값이 읽히는 것으로 확인한다.
    const restOn = async (x: number) => {
      await expect(async () => {
        await page.mouse.move(x - 1, 380);
        await page.mouse.move(x, 380);
        const now = await pointerReadout(page);
        expect(now.value).not.toBeNull();
        expect(now.value).toBe(now.expected);
      }).toPass();
      return pointerReadout(page);
    };

    // 누르면 오른쪽 패널이 열려 지도 칸이 줄어든다. 마우스는 움직이지 않는다.
    const before = await restOn(640);
    const wide = await width();
    await page.mouse.click(640, 380);
    await expect(cellPanel(page)).toBeVisible();
    await expect.poll(width).toBeLessThan(wide);
    const clicked = await expectShifted(before.lon);
    await expectUnderMouse(641, clicked.lon);

    // 키보드로 왼쪽 패널을 열면 지도 칸의 왼쪽 끝이 마우스 쪽으로 옮겨진다. 먼저 눌러서 닫아 둔다.
    const layersButton = page.getByRole("button", { name: "레이어", exact: true });
    const narrow = await width();
    await layersButton.click();
    await expect.poll(width).toBeGreaterThan(narrow);
    const closed = await restOn(430);
    const open = await width();
    await layersButton.focus();
    await page.keyboard.press("Enter");
    await expect.poll(width).toBeLessThan(open);
    const reopened = await expectShifted(closed.lon);
    await expectUnderMouse(431, reopened.lon);
  });

  test("10. 범례의 색 칸은 지도에 보이는 색과 같고, 불투명도를 바꾸면 함께 바뀐다", async ({ page }) => {
    const errors = collectErrors(page);
    await serveAnalysisFixtures(page);
    await openMap(page, BACKDROP_STYLE);
    // 색 칸은 매우 높음 → 매우 낮음 순서다.
    const swatches = page.getByRole("list", { name: "종합 위험도 범례" }).locator("li > span[aria-hidden]:not([data-legend])");
    await expect(swatches).toHaveCount(5);
    const classes = [...FIXTURE_META.metrics.find((item) => item.key === "risk")!.classes].reverse();
    const points: { x: number; y: number }[] = [];
    for (const { level } of classes) {
      const cell = FIXTURE_CELLS.cells.find(({ values }) => classes.find((item) => values.risk >= item.min)!.level === level)!;
      const { lon, lat } = centerOf(cell);
      points.push(await screenPoint(page, lon, lat));
    }
    const expectSameColors = async () => {
      for (const [index, point] of points.entries()) await expectColor(page, point, await swatchColor(page, swatches.nth(index)));
    };

    await expectSameColors();
    const before = await swatchColor(page, swatches.first());

    await page.getByRole("slider", { name: "불투명도" }).fill("40");
    await expect.poll(() => swatchColor(page, swatches.first())).not.toEqual(before);
    await expectSameColors();
    expect(errors.consoleErrors).toEqual([]);
  });
});

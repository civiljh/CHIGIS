/**
 * 개발 구역: 지도에 그리기·편집, 조건 입력, 분석 결과.
 * 구역 분석의 응답은 시험용 자료(data_status "simulated", 지어낸 유산 이름과 수치)를 page.route로 준다. 실제 분석이 아니다.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";
import type { ZoneRequest } from "../src/lib/api";
import { makeZoneAnalysis } from "../src/test-utils/api-fixtures";
import {
  BASEMAP_HOST,
  canvas,
  collectErrors,
  coordinateText,
  expectMapState,
  mapContainer,
  serveAnalysisFixtures,
  settledScale,
  useFakeBasemap,
} from "./helpers";
import { decodePng, hexToRgb, isClose, type Rgb } from "./png";

const ACCENT = hexToRgb("#0a6652");
const WHITE = hexToRgb("#ffffff");

test.beforeEach(async ({ page }) => {
  await useFakeBasemap(page);
});

interface ZoneServer {
  requests: ZoneRequest[];
  /** 다음 요청부터 서버 오류로 답하거나 되돌린다 */
  fail: (on: boolean) => void;
}

async function openApp(page: Page): Promise<ZoneServer> {
  await serveAnalysisFixtures(page, "ready");
  const requests: ZoneRequest[] = [];
  let failing = false;
  await page.route(
    (url) => url.pathname === "/api/v1/zones/analyze",
    (route) => {
      requests.push(route.request().postDataJSON() as ZoneRequest);
      if (!failing) return route.fulfill({ json: makeZoneAnalysis() });
      const error = { code: "internal_error", message: "시험용 서버 오류입니다.", details: null };
      return route.fulfill({ status: 500, json: { error } });
    },
  );
  await page.goto("/");
  await expectMapState(page, "ready");
  return { requests, fail: (on) => (failing = on) };
}

const zonePanel = (page: Page): Locator => page.getByRole("complementary", { name: "개발 구역" });
const cellPanel = (page: Page): Locator => page.getByRole("complementary", { name: "선택한 격자" });
const bar = (page: Page): Locator => page.getByRole("region", { name: "그리기 안내" });
const results = (page: Page): Locator => page.getByRole("region", { name: "분석 결과" });
const toolbarButton = (page: Page, name: string): Locator =>
  page.getByRole("banner").getByRole("button", { name, exact: true });

async function openZonePanel(page: Page): Promise<void> {
  await toolbarButton(page, "개발 구역").click();
  await expect(zonePanel(page)).toBeVisible();
}

/** 지도 칸의 크기가 바뀐 뒤(패널, 그리기 띠) 그림판이 따라 바뀔 때까지 기다린다. */
async function mapSettled(page: Page): Promise<void> {
  await expect
    .poll(async () => {
      const [outer, inner] = await Promise.all([mapContainer(page).boundingBox(), canvas(page).boundingBox()]);
      return outer && inner ? Math.abs(outer.width - inner.width) + Math.abs(outer.height - inner.height) : -1;
    })
    .toBeLessThanOrEqual(1);
}

/** 지도 가운데에서 (dx, dy)px 떨어진 화면 점. 지도 크기가 바뀌어도 가운데의 좌표는 그대로다. */
async function at(page: Page, dx: number, dy: number): Promise<{ x: number; y: number }> {
  const box = (await canvas(page).boundingBox())!;
  return { x: Math.round(box.x + box.width / 2 + dx), y: Math.round(box.y + box.height / 2 + dy) };
}

type Offset = readonly [dx: number, dy: number];

const SQUARE: readonly Offset[] = [
  [-60, -40],
  [20, -40],
  [20, 40],
  [-60, 40],
];
/** 휴대전화 크기에서는 지도가 작게 보여 SQUARE는 100㎢를 넘는다. 대각선이 80px 이상이라 편집할 때 확대하지 않는다. */
const SMALL: readonly Offset[] = [
  [-40, -30],
  [20, -30],
  [20, 30],
  [-40, 30],
];
const OTHER: readonly Offset[] = [
  [80, -30],
  [140, -30],
  [140, 30],
  [80, 30],
];

async function click(page: Page, [dx, dy]: Offset, options?: { button: "right" }): Promise<void> {
  const point = await at(page, dx, dy);
  await page.mouse.click(point.x, point.y, options);
}

/** 누른 채로 점들을 차례로 지나 끌고 뗀다. */
async function drag(page: Page, [first, ...rest]: readonly Offset[]): Promise<void> {
  const start = await at(page, ...first!);
  await page.mouse.move(start.x, start.y);
  await page.mouse.down();
  for (const offset of rest) {
    const point = await at(page, ...offset);
    await page.mouse.move(point.x, point.y, { steps: 8 });
  }
  await page.mouse.up();
}

/** 그리기 버튼을 누르고, 도구가 준비돼 지도에 초점이 올 때까지 기다린다. */
async function startDrawing(page: Page, kind: "다각형" | "원형" | "자유형"): Promise<void> {
  await zonePanel(page).getByRole("button", { name: `${kind} 그리기` }).click();
  await expect(bar(page)).toBeVisible();
  await expect(canvas(page)).toBeFocused();
  await mapSettled(page);
}

async function drawPolygon(page: Page, points: readonly Offset[] = SQUARE): Promise<void> {
  await startDrawing(page, "다각형");
  for (const point of points) await click(page, point);
  await bar(page).getByRole("button", { name: "그리기 완료" }).click();
  await expect(bar(page)).toBeHidden();
  await mapSettled(page);
}

async function analyze(page: Page): Promise<void> {
  await zonePanel(page).getByLabel("개발 유형").selectOption("housing");
  await zonePanel(page).getByRole("button", { name: /^분석/ }).click();
  await expect(results(page)).toContainText("시험용 권고 문장입니다.");
}

/** 그 화면 점 둘레에 그 색의 화소가 있는지 */
async function colorNear(page: Page, offset: Offset, color = ACCENT, size = 10): Promise<boolean> {
  const point = await at(page, ...offset);
  const clip = { x: point.x - size / 2, y: point.y - size / 2, width: size, height: size };
  const image = decodePng(await page.screenshot({ clip, type: "png" }));
  for (let y = 0; y < image.height; y += 1) {
    for (let x = 0; x < image.width; x += 1) if (isClose(image.pixel(x, y), color, 24)) return true;
  }
  return false;
}

async function pixelAt(page: Page, offset: Offset): Promise<Rgb> {
  const point = await at(page, ...offset);
  const clip = { x: point.x, y: point.y, width: 1, height: 1 };
  return decodePng(await page.screenshot({ clip, type: "png" })).pixel(0, 0);
}

const rgb = ({ r, g, b }: Rgb): string => `rgb(${r}, ${g}, ${b})`;

/** 사각형의 위쪽 변 가운데에 구역 선이 그려졌는지 */
const expectZoneLine = (page: Page, offset: Offset, visible = true): Promise<void> =>
  expect.poll(() => colorNear(page, offset), { message: `구역 선 ${offset.join(",")}` }).toBe(visible);

/** 지도에서 난 오류. 앱은 콘솔에 경고로 남겨 collectErrors(error만 모은다)에는 잡히지 않는다. */
function collectMapErrors(page: Page): string[] {
  const found: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "warning" && message.text().startsWith("지도에서 오류가 났습니다.")) found.push(message.text());
  });
  return found;
}

/** 그 화면 점을 세로로 지나는 12px. 점을 지나는 가로 선의 단면이다. */
async function across(page: Page, offset: Offset): Promise<Rgb[]> {
  const point = await at(page, ...offset);
  const clip = { x: point.x, y: point.y - 6, width: 1, height: 12 };
  const image = decodePng(await page.screenshot({ clip, type: "png" }));
  return Array.from({ length: image.height }, (_, y) => image.pixel(0, y));
}

const isWhite = (color: Rgb): boolean => isClose(color, WHITE, 24);
const sameStrip = (strip: Rgb[], other: Rgb[]): boolean => strip.every((color, i) => isClose(color, other[i]!, 8));

/** 단면 가운데의 선과 그 바로 위아래의 흰색. 지도 크기가 바뀌면 반 화소쯤 밀릴 수 있어 범위로 본다. */
const casedLine = (strip: Rgb[]) => ({
  above: strip.slice(1, 5).some(isWhite),
  line: strip.slice(4, 8).some((color) => isClose(color, ACCENT, 24)),
  below: strip.slice(7, 11).some(isWhite),
});

const expectCased = (page: Page, offset: Offset, when: string): Promise<void> =>
  expect
    .poll(async () => casedLine(await across(page, offset)), { message: when })
    .toEqual({ above: true, line: true, below: true });

/** 단면이 그리기 전과 같다(남은 선이 없다). */
const expectBare = (page: Page, offset: Offset, bare: Rgb[], when: string): Promise<void> =>
  expect.poll(async () => sameStrip(await across(page, offset), bare), { message: when }).toBe(true);

/** 단면에서 바탕과 다른 화소의 수. 선과 테두리를 합친 굵기다. */
const paintedRows = (strip: Rgb[], bare: Rgb[]): number =>
  strip.filter((color, i) => !isClose(color, bare[i]!, 24)).length;

/** 저장한 마지막 구역의 바깥 고리 */
const savedRing = (page: Page): Promise<[number, number][]> =>
  page.evaluate(() => {
    const data = JSON.parse(window.localStorage.getItem("chigis.zones.v1")!) as {
      zones: { geometry: { coordinates: [number, number][][] } }[];
    };
    return data.zones.at(-1)!.geometry.coordinates[0]!;
  });

/** 그 화면 점에 마우스를 두고 상태 표시줄의 좌표를 읽는다. */
async function lonLatAt(page: Page, [dx, dy]: Offset): Promise<[lon: number, lat: number]> {
  const readout = coordinateText(page);
  const near = await at(page, dx + 5, dy + 5);
  await page.mouse.move(near.x, near.y);
  await expect(readout).toContainText("커서");
  const before = await readout.innerText();
  const point = await at(page, dx, dy);
  await page.mouse.move(point.x, point.y);
  await expect(readout).not.toHaveText(before, { useInnerText: true });
  const [, lon, lat] = /경도 (\d+\.\d+)\s+위도 (\d+\.\d+)/.exec(await readout.innerText())!;
  return [Number(lon), Number(lat)];
}

const mercatorY = (lat: number): number => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

/** 저장한 꼭짓점이 누른 자리(지도 가운데에서의 px)와 2px 안에서 같고 더 있지 않은지. 누른 뒤로 지도가 움직이지 않아야 한다. */
async function expectSavedAt(page: Page, pressed: readonly Offset[]): Promise<void> {
  const ring = await savedRing(page);
  const [lon0, lat0] = await lonLatAt(page, [0, 0]);
  const [lon1, lat1] = await lonLatAt(page, [100, 100]);
  const saved = ring.slice(0, -1).map(([lon, lat]) => ({
    x: Math.round(((lon - lon0) / (lon1 - lon0)) * 100),
    y: Math.round(((mercatorY(lat) - mercatorY(lat0)) / (mercatorY(lat1) - mercatorY(lat0))) * 100),
  }));
  expect(saved, JSON.stringify(saved)).toHaveLength(pressed.length);
  for (const [dx, dy] of pressed) {
    const near = saved.some(({ x, y }) => Math.abs(x - dx) <= 2 && Math.abs(y - dy) <= 2);
    expect(near, `누른 자리 (${dx}, ${dy}), 저장 ${JSON.stringify(saved)}`).toBe(true);
  }
}

/** 마우스를 지도를 가로질러 띠의 버튼까지 옮겨 누른다. 따라다니는 점이 있으면 지도 가장자리까지 따라온다. */
async function walkTo(page: Page, name: string, via: Offset): Promise<void> {
  const far = await at(page, ...via);
  await page.mouse.move(far.x, far.y, { steps: 10 });
  const box = (await bar(page).getByRole("button", { name }).boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 20 });
  await page.mouse.down();
  await page.mouse.up();
}

const vertices = (request: ZoneRequest): number => request.geometry.coordinates[0]!.length - 1;

test.describe("개발 구역", () => {
  test("1. 다각형을 그리고 조건을 넣어 분석 결과를 본다", async ({ page }) => {
    const errors = collectErrors(page);
    const server = await openApp(page);
    await openZonePanel(page);

    await startDrawing(page, "다각형");
    await expect(bar(page)).toContainText("지도를 눌러 꼭짓점을 찍으세요");
    await expect(zonePanel(page)).toContainText("지도에서 그리거나 고치는 중입니다");
    for (const point of SQUARE) await click(page, point);
    await bar(page).getByRole("button", { name: "그리기 완료" }).click();

    await expect(bar(page)).toBeHidden();
    await expect(zonePanel(page).getByRole("heading", { level: 2 })).toBeFocused();
    await expect(zonePanel(page).getByRole("button", { name: "구역 1" })).toHaveAttribute("aria-pressed", "true");
    await mapSettled(page);
    await expectZoneLine(page, [-20, -40]);
    await expect(cellPanel(page)).toBeHidden();

    await analyze(page);
    expect(server.requests).toHaveLength(1);
    expect(vertices(server.requests[0]!)).toBe(4);
    expect(server.requests[0]!.conditions.development_type).toBe("housing");
    expect(errors).toEqual({ pageErrors: [], consoleErrors: [] });
  });

  test("2. 마지막 점을 두 번 눌러 끝내도 지도가 확대되거나 격자가 골라지지 않고, 잠시 뒤에는 다시 고른다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await startDrawing(page, "다각형");
    for (const point of SQUARE.slice(0, 3)) await click(page, point);
    const scale = await settledScale(page);
    const last = await at(page, ...SQUARE[3]!);
    await page.mouse.dblclick(last.x, last.y);

    await expect(bar(page)).toBeHidden();
    await expect(zonePanel(page).getByRole("button", { name: "구역 1" })).toBeVisible();
    await mapSettled(page);
    await page.waitForTimeout(800);
    expect(await settledScale(page)).toBe(scale);
    await expect(cellPanel(page)).toBeHidden();

    await click(page, [200, 160]);
    await expect(cellPanel(page)).toBeVisible();
  });

  test("3. 그리는 동안에는 지도를 눌러도 격자를 고르지 않고 커서 좌표는 그대로 바뀐다. Esc로 취소하면 돌아온다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await startDrawing(page, "다각형");

    await click(page, [0, 0]);
    await click(page, [60, 0]);
    await expect(cellPanel(page)).toBeHidden();
    const before = await coordinateText(page).innerText();
    const elsewhere = await at(page, -100, 100);
    await page.mouse.move(elsewhere.x, elsewhere.y);
    await expect(coordinateText(page)).not.toHaveText(before, { useInnerText: true });

    await page.keyboard.press("Escape");

    await expect(bar(page)).toBeHidden();
    await expect(zonePanel(page)).toContainText("아직 만든 구역이 없습니다");
    await page.waitForTimeout(600);
    await click(page, [0, 0]);
    await expect(cellPanel(page)).toBeVisible();
  });

  test("4. 꼭짓점을 옮겨 저장하면 다시 분석하라고 알리고, 다시 분석하면 새 모양을 보낸다", async ({ page }) => {
    const server = await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    await analyze(page);

    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
    await expect(bar(page)).toContainText("꼭짓점을 끌어 옮기고");
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);
    await drag(page, [SQUARE[2]!, [50, 70]]);
    await bar(page).getByRole("button", { name: "편집 완료" }).click();

    await expect(bar(page)).toBeHidden();
    await expect(results(page)).toContainText("구역이나 조건이 바뀌었습니다. 다시 분석하세요.");
    await zonePanel(page).getByRole("button", { name: /^분석/ }).click();
    await expect(results(page)).not.toContainText("다시 분석하세요");

    expect(server.requests).toHaveLength(2);
    const [first, second] = server.requests.map((request) => request.geometry.coordinates[0]!.map(String));
    expect(second).toHaveLength(first!.length);
    // 끈 꼭짓점 하나만 바뀌고 나머지는 그대로다(지도가 끌리지 않았다).
    expect(first!.slice(0, -1).filter((point) => !second!.includes(point))).toHaveLength(1);
  });

  test("5. 변 가운데 점으로 꼭짓점을 더하고, 지우기 단추와 오른쪽 버튼으로 지우고, 통째로 옮긴다", async ({ page }) => {
    const server = await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);

    await click(page, [-20, -40]);
    await drag(page, [[-20, -40], [-20, -100]]);
    const remove = bar(page).getByRole("button", { name: "꼭짓점 지우기" });
    await remove.click();
    await expect(remove).toHaveAttribute("aria-pressed", "true");
    await expect(bar(page)).toContainText("지울 꼭짓점을 누르세요");
    await mapSettled(page);
    await click(page, [20, 40]);
    await remove.click();
    await mapSettled(page);
    await click(page, [-60, 40], { button: "right" });
    await remove.click();
    await mapSettled(page);
    await click(page, [20, -40]);
    await expect(bar(page)).toContainText("꼭짓점은 3개 이상 남아야 합니다.");
    await remove.click();
    await mapSettled(page);
    // 꼭짓점과 가운데 점에서 먼 안쪽을 잡고 위로 끈다. 끌기는 첫 움직임의 위치에서 시작된다.
    await drag(page, [[-20, -60], [-20, -140]]);
    await bar(page).getByRole("button", { name: "편집 완료" }).click();

    await expect(bar(page)).toBeHidden();
    await mapSettled(page);
    // 옮긴 세모의 밑변 가운데. 끌기는 첫 움직임(10px)부터 세므로 70px 올라간다.
    await expectZoneLine(page, [-20, -110]);
    await analyze(page);
    expect(vertices(server.requests[0]!)).toBe(3);
  });

  test("6. 원형과 자유형을 끌어서 그린다", async ({ page }) => {
    const server = await openApp(page);
    await openZonePanel(page);

    await startDrawing(page, "원형");
    await expect(bar(page)).toContainText("원의 가운데에서 바깥쪽으로 끌어 그리세요");
    await drag(page, [[-60, 0], [-20, 0]]);
    await expect(bar(page)).toBeHidden();
    await mapSettled(page);
    await expectZoneLine(page, [-60, -40]);
    await analyze(page);
    expect(vertices(server.requests[0]!)).toBe(64);

    await startDrawing(page, "자유형");
    await drag(page, [[60, -40], [120, -40], [140, 0], [110, 40], [60, 30], [50, -10], [60, -40]]);
    await expect(bar(page)).toBeHidden();
    await expect(zonePanel(page).getByRole("button", { name: "구역 2" })).toHaveAttribute("aria-pressed", "true");
    await mapSettled(page);
    await analyze(page);
    expect(vertices(server.requests[1]!)).toBeGreaterThan(8);
    expect(vertices(server.requests[1]!)).toBeLessThanOrEqual(2000);
  });

  test("7. 끄는 도중에 Esc로 취소해도 지도를 다시 끌 수 있다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await startDrawing(page, "원형");
    const from = await at(page, 0, 0);
    await page.mouse.move(from.x, from.y);
    await page.mouse.down();
    await page.mouse.move(from.x + 50, from.y, { steps: 5 });

    await page.keyboard.press("Escape");

    await expect(bar(page)).toBeHidden();
    await page.mouse.up();
    await expect(zonePanel(page)).toContainText("아직 만든 구역이 없습니다");
    await mapSettled(page);
    const spot = await at(page, -150, -150);
    const read = async () => {
      await page.mouse.move(spot.x + 1, spot.y);
      await page.mouse.move(spot.x, spot.y);
      return coordinateText(page).innerText();
    };
    const before = await read();
    await page.waitForTimeout(600);
    await drag(page, [[0, 120], [150, 120]]);
    await expect.poll(read).not.toBe(before);
  });

  test("8. 구역 두 개를 만들어 고르고, 이름을 바꾸고, 지운다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    await drawPolygon(page, OTHER);
    await expectZoneLine(page, [-20, -40]);
    await expectZoneLine(page, [110, -30]);

    await zonePanel(page).getByRole("button", { name: "구역 1" }).click();
    await zonePanel(page).getByRole("button", { name: "이름 바꾸기" }).click();
    await zonePanel(page).getByLabel("구역 이름").fill("북쪽 부지");
    await zonePanel(page).getByRole("button", { name: "저장" }).click();
    await expect(zonePanel(page).getByRole("button", { name: "북쪽 부지" })).toHaveAttribute("aria-pressed", "true");

    await zonePanel(page).getByRole("button", { name: "구역 2" }).click();
    await zonePanel(page).getByRole("button", { name: "삭제" }).click();
    await zonePanel(page).getByRole("button", { name: "삭제하기" }).click();

    await expect(zonePanel(page).getByRole("button", { name: "구역 2" })).toHaveCount(0);
    await expectZoneLine(page, [110, -30], false);
    await expectZoneLine(page, [-20, -40]);
  });

  test("9. 키보드만으로 좌표를 넣어 만들고 분석한다", async ({ page }) => {
    const server = await openApp(page);
    await toolbarButton(page, "개발 구역").focus();
    await page.keyboard.press("Enter");
    await expect(zonePanel(page).getByRole("heading", { level: 2 })).toBeFocused();

    await zonePanel(page).getByRole("button", { name: "좌표로 만들기" }).focus();
    await page.keyboard.press("Enter");
    // 안내 문장 아래의 주소 칸과 "찾기"를 지나 중심 경도로 간다.
    await page.keyboard.press("Tab");
    await expect(zonePanel(page).getByRole("textbox", { name: "주소로 찾기" })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(zonePanel(page).getByRole("button", { name: "찾기", exact: true })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(zonePanel(page).getByLabel("중심 경도")).toBeFocused();
    await page.keyboard.type("129.3");
    await page.keyboard.press("Tab");
    await page.keyboard.type("35.85");
    await page.keyboard.press("Tab"); // 지도 중심 좌표로 채우기
    await page.keyboard.press("Tab");
    await page.keyboard.type("300");
    await page.keyboard.press("Tab");
    await page.keyboard.type("200");
    await page.keyboard.press("Enter");

    await expect(zonePanel(page).getByRole("button", { name: "구역 1" })).toHaveAttribute("aria-pressed", "true");
    const type = zonePanel(page).getByLabel("개발 유형");
    await type.focus();
    await page.keyboard.press("ArrowDown");
    await zonePanel(page).getByRole("button", { name: /^분석/ }).focus();
    await page.keyboard.press("Enter");

    await expect(results(page)).toContainText("시험용 권고 문장입니다.");
    expect(vertices(server.requests[0]!)).toBe(4);
  });

  test("10. 서버 오류를 알리고 다시 시도할 수 있다", async ({ page }) => {
    const server = await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    server.fail(true);
    await zonePanel(page).getByLabel("개발 유형").selectOption("housing");
    await zonePanel(page).getByRole("button", { name: /^분석/ }).click();

    const alert = zonePanel(page).getByRole("alert");
    await expect(alert).toContainText("시험용 서버 오류입니다.");
    await expect(results(page)).toHaveCount(0);
    server.fail(false);
    await alert.getByRole("button", { name: "다시 시도" }).click();

    await expect(results(page)).toContainText("시험용 권고 문장입니다.");
    await expect(alert).toHaveCount(0);
  });

  test("11. 새로 고쳐도 구역이 남고 패널을 열지 않아도 지도에 보인다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);

    await page.reload();
    await expectMapState(page, "ready");

    await expect(zonePanel(page)).toBeHidden();
    await openZonePanel(page);
    await mapSettled(page);
    await expect(zonePanel(page).getByRole("button", { name: "구역 1" })).toBeVisible();
    await expectZoneLine(page, [-20, -40]);
  });

  test("12. 배경지도를 바꿔도 구역이 남고, 그리던 중이면 알리고 이어서 그린다", async ({ page }) => {
    const errors = collectErrors(page);
    await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    await page.getByRole("radio", { name: /배경 없음/ }).check();
    await expectMapState(page, "ready");
    await expectZoneLine(page, [-20, -40]);

    await startDrawing(page, "다각형");
    await click(page, [60, 70]);
    await click(page, [120, 70]);
    await page.getByRole("radio", { name: /일반 지도/ }).check();

    await expect(bar(page)).toContainText("배경지도가 바뀌어 그리던 모양이 지워졌습니다. 다시 그려 주세요.");
    await expectMapState(page, "ready");
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);
    for (const point of OTHER) await click(page, point);
    await bar(page).getByRole("button", { name: "그리기 완료" }).click();

    await expect(zonePanel(page).getByRole("button", { name: "구역 2" })).toBeVisible();
    await mapSettled(page);
    await expectZoneLine(page, [-20, -40]);
    await expectZoneLine(page, [110, -30]);
    expect(errors).toEqual({ pageErrors: [], consoleErrors: [] });
  });
  test("12-2. 배경지도를 쓸 수 없어 대체 배경으로 열려도, 다시 시도로 돌아와도 구역이 남는다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    await page.route(`https://${BASEMAP_HOST}/**`, (route) => route.abort("internetdisconnected"));

    await page.reload();
    await expectMapState(page, "fallback");
    await openZonePanel(page);
    await mapSettled(page);
    await expectZoneLine(page, [-20, -40]);

    await useFakeBasemap(page);
    await page.getByRole("button", { name: "다시 시도", exact: true }).click();

    await expectMapState(page, "ready");
    await expectZoneLine(page, [-20, -40]);
  });

  test("13. '그리기 완료'로 옮겨 간 커서나 Enter 때의 커서 자리는 저장되지 않고 누른 자리만 남는다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await startDrawing(page, "다각형");
    for (const point of SQUARE) await click(page, point);
    await walkTo(page, "그리기 완료", [200, -100]);
    await expect(bar(page)).toBeHidden();
    await mapSettled(page);
    await expectSavedAt(page, SQUARE);

    await startDrawing(page, "다각형");
    for (const point of OTHER.slice(0, 3)) await click(page, point);
    const away = await at(page, 200, 150);
    await page.mouse.move(away.x, away.y, { steps: 10 });
    await page.keyboard.press("Enter");
    await expect(bar(page)).toBeHidden();
    await mapSettled(page);
    await expectSavedAt(page, OTHER.slice(0, 3));
  });

  test("14. 편집에서 가운데 점을 누르거나 끌어 더한 꼭짓점도 누른 자리에 저장된다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);
    await click(page, [-20, -40]);
    await drag(page, [[20, 0], [60, 0]]);
    await walkTo(page, "편집 완료", [-200, -100]);
    await expect(bar(page)).toBeHidden();
    await mapSettled(page);
    await expectSavedAt(page, [...SQUARE, [-20, -40], [60, 0]]);
  });

  test("15. 구역 안의 색은 그리는 중, 저장한 뒤, 고치는 중, 두 구역이 겹친 곳에서도 그리기 전과 같다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await mapSettled(page);
    const inside: Offset = [-20, 0];
    const before = await pixelAt(page, inside);
    const expectUnpainted = async (when: string) => {
      const now = await pixelAt(page, inside);
      expect(isClose(now, before, 2), `${when}: ${rgb(now)} / 그리기 전 ${rgb(before)}`).toBe(true);
    };

    await startDrawing(page, "다각형");
    for (const point of SQUARE) await click(page, point);
    await expectZoneLine(page, [-20, -40]);
    await expectUnpainted("그리는 중");
    await bar(page).getByRole("button", { name: "그리기 완료" }).click();
    await expect(bar(page)).toBeHidden();
    await mapSettled(page);
    await expectZoneLine(page, [-20, -40]);
    await expectUnpainted("저장한 뒤");

    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);
    await expectZoneLine(page, [-20, -40]);
    await expectUnpainted("고치는 중");
    await bar(page).getByRole("button", { name: "취소" }).click();
    await mapSettled(page);

    await drawPolygon(page, [[-40, -20], [60, -20], [60, 60], [-40, 60]]);
    await expectZoneLine(page, [10, -20]);
    await expectUnpainted("두 구역이 겹친 곳");
  });

  test("16. 고치는 동안에는 패널 내용에 초점을 옮겨 키보드로 스크롤할 수 있고, 끝나면 Tab 순서가 돌아온다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await drawPolygon(page);
    const content = zonePanel(page).getByRole("group", { name: "개발 구역" });
    await expect(content).toHaveCount(0);

    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
    await expect(bar(page)).toBeVisible();
    await zonePanel(page).getByRole("button", { name: "닫기" }).focus();
    await page.keyboard.press("Tab");

    await expect(content).toBeFocused();
    await expect(content).toHaveCSS("outline-style", "solid");
    await expect(content).toHaveCSS("outline-width", "2px");
    expect(await content.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
    const top = () => content.evaluate((node) => node.scrollTop);
    const start = await top();
    await page.keyboard.press("PageDown");
    await expect.poll(top).toBeGreaterThan(start);

    await bar(page).getByRole("button", { name: "취소" }).click();
    await expect(content).toHaveCount(0);
  });

  test("20. 그리는 중과 고치는 중의 선은 저장한 구역처럼 흰 테두리를 두른다", async ({ page }) => {
    await openApp(page);
    await openZonePanel(page);
    await mapSettled(page);
    // 위쪽 변의 4분의 1 지점. 가운데에는 편집에서 더하는 점이 있다.
    const quarter: Offset = [-40, -40];
    const moved: Offset = [-40, -5];
    const bare = await across(page, quarter);
    const bareMoved = await across(page, moved);
    expect([...bare, ...bareMoved].some(isWhite), "바탕은 흰색이 아니다").toBe(false);

    await startDrawing(page, "다각형");
    for (const point of SQUARE) await click(page, point);
    await expectCased(page, quarter, "그리는 중");
    const drawing = paintedRows(await across(page, quarter), bare);

    await bar(page).getByRole("button", { name: "그리기 완료" }).click();
    await expect(bar(page)).toBeHidden();
    await mapSettled(page);
    await expectCased(page, quarter, "저장한 뒤");
    const saved = paintedRows(await across(page, quarter), bare);
    expect(Math.abs(drawing - saved), `그리는 중 ${drawing}px, 저장한 뒤 ${saved}px`).toBeLessThanOrEqual(1);

    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);
    // 통째로 옮기면 새 자리의 선은 편집 도구만 그린다(저장한 구역의 레이어는 고치는 구역을 뺀다).
    // 끌기는 첫 움직임(5px)부터 세므로 35px 내려간다.
    await drag(page, [[-20, 0], [-20, 40]]);
    await expectCased(page, moved, "고치는 중");
    await expectBare(page, quarter, bare, "옮기기 전 자리");
  });

  test("21. 끝내거나 취소하거나 배경지도를 바꿔도 그리기 도구의 선이 남지 않고 지도 오류가 없다", async ({ page }) => {
    const errors = collectErrors(page);
    const mapErrors = collectMapErrors(page);
    await openApp(page);
    await openZonePanel(page);
    await mapSettled(page);
    const edge: Offset = [100, -30];
    const bare = await across(page, edge);
    const drawAndCancel = async (when: string, empty: Rgb[]) => {
      for (const point of OTHER) await click(page, point);
      await expectCased(page, edge, when);
      await page.keyboard.press("Escape");
      await expect(bar(page)).toBeHidden();
      await mapSettled(page);
      await expectBare(page, edge, empty, `${when}, 취소한 뒤`);
    };

    await drawPolygon(page);
    await startDrawing(page, "다각형");
    await drawAndCancel("끝낸 뒤의 그리기", bare);

    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).click();
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);
    await bar(page).getByRole("button", { name: "취소" }).click();
    await mapSettled(page);
    await startDrawing(page, "다각형");
    await drawAndCancel("편집을 취소한 뒤의 그리기", bare);

    await startDrawing(page, "다각형");
    await click(page, [100, 80]);
    await page.getByRole("radio", { name: /배경 없음/ }).check();
    await expect(bar(page)).toContainText("배경지도가 바뀌어 그리던 모양이 지워졌습니다.");
    await expectMapState(page, "ready");
    await expect(canvas(page)).toBeFocused();
    await expectZoneLine(page, [-20, -40]);
    await mapSettled(page);
    let empty = await across(page, edge);
    await expect
      .poll(async () => {
        const last = empty;
        empty = await across(page, edge);
        return sameStrip(last, empty);
      })
      .toBe(true);
    await drawAndCancel("배경지도를 바꾼 뒤", empty);

    expect(mapErrors).toEqual([]);
    expect(errors).toEqual({ pageErrors: [], consoleErrors: [] });
  });
});

/** 화면 밖으로 넘친 폭(px). 0이어야 한다. */
const overflow = (locator: Locator): Promise<number> => locator.evaluate((node) => node.scrollWidth - node.clientWidth);

test.describe("개발 구역: 휴대전화 크기", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("17. 원을 그리고 결과를 읽는다. 가로로 넘치지 않는다", async ({ page }) => {
    await openApp(page);
    expect(await overflow(page.getByRole("banner"))).toBe(0);
    await openZonePanel(page);

    await startDrawing(page, "원형");
    await expect(zonePanel(page)).toBeHidden();
    expect(await overflow(bar(page))).toBe(0);
    await drag(page, [[0, 0], [25, 0]]);

    await expect(zonePanel(page)).toBeVisible();
    await expect(zonePanel(page).getByRole("heading", { level: 2 })).toBeFocused();
    await zonePanel(page).getByLabel("개발 유형").selectOption("housing");
    await zonePanel(page).getByRole("button", { name: /^분석/ }).click();

    await expect(results(page)).toContainText("시험용 권고 문장입니다.");
    // 결과의 첫머리가 패널 안에 보인다.
    await expect
      .poll(async () => {
        const [panel, region] = await Promise.all([zonePanel(page).boundingBox(), results(page).boundingBox()]);
        return panel && region ? region.y >= panel.y && region.y <= panel.y + panel.height - 48 : false;
      })
      .toBe(true);
    expect(await overflow(page.locator("html"))).toBe(0);

    await zonePanel(page).getByRole("button", { name: "지도에서 보기" }).click();
    await expect(zonePanel(page)).toBeHidden();
    await expect(canvas(page)).toBeFocused();
  });

  test("18. 360px에서도 도구 막대와 그리기 띠가 넘치지 않는다", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await openApp(page);
    const banner = page.getByRole("banner");
    expect(await overflow(banner)).toBe(0);
    // 520px 아래에서는 언어 스위치의 자리를 내려고 도구 막대의 "전체 보기"를 감춘다. 지도 위의 같은 단추는 남는다.
    await expect(banner.getByRole("button", { name: "전체 보기", exact: true, includeHidden: true })).toBeHidden();
    await expect(page.getByRole("button", { name: "경주시 전체 보기" })).toBeVisible();
    for (const name of ["레이어", "개발 구역", "정보"]) {
      const box = (await toolbarButton(page, name).boundingBox())!;
      expect(box.x + box.width, name).toBeLessThanOrEqual(360);
    }
    await openZonePanel(page);
    await startDrawing(page, "다각형");
    expect(await overflow(bar(page))).toBe(0);
    expect(await overflow(page.locator("html"))).toBe(0);
  });
});

test.describe("개발 구역: 손가락으로 누르는 화면", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("19. 톡톡 눌러 그려 끝내면 패널이 다시 열리고, 꼭짓점 지우기로 지운다", async ({ page }) => {
    const server = await openApp(page);
    await openZonePanel(page);
    await startDrawing(page, "다각형");
    await expect(zonePanel(page)).toBeHidden();
    const tap = async (offset: Offset) => {
      const point = await at(page, ...offset);
      await page.touchscreen.tap(point.x, point.y);
    };
    for (const point of SMALL) await tap(point);
    await bar(page).getByRole("button", { name: "그리기 완료" }).tap();
    await expect(zonePanel(page)).toBeVisible();
    await expect(zonePanel(page).getByRole("button", { name: "구역 1" })).toBeVisible();
    await zonePanel(page).getByRole("button", { name: "닫기" }).tap();
    await mapSettled(page);
    await expectSavedAt(page, SMALL);
    await openZonePanel(page);

    await zonePanel(page).getByRole("button", { name: "모양 고치기" }).tap();
    await expect(canvas(page)).toBeFocused();
    await mapSettled(page);
    await bar(page).getByRole("button", { name: "꼭짓점 지우기" }).tap();
    await mapSettled(page);
    await tap(SMALL[0]!);
    await bar(page).getByRole("button", { name: "편집 완료" }).tap();

    await zonePanel(page).getByLabel("개발 유형").selectOption("housing");
    await zonePanel(page).getByRole("button", { name: /^분석/ }).tap();
    await expect(results(page)).toContainText("시험용 권고 문장입니다.");
    expect(vertices(server.requests[0]!)).toBe(3);

    // 첫 점을 다시 눌러 끝내도 패널이 다시 열린다.
    await startDrawing(page, "다각형");
    const triangle: readonly Offset[] = [
      [40, -60],
      [90, -60],
      [90, -10],
    ];
    for (const point of triangle) await tap(point);
    // 손가락 누름 뒤에 브라우저가 만드는 click이, 그 누름으로 열린 화면에 떨어지면 안 된다. 지도 밖이 받은 click을 모은다.
    const outsideClicks = await page.evaluateHandle(() => {
      const clicked: string[] = [];
      const record = ({ target }: Event) => {
        const element = target as Element;
        if (!element.matches("canvas.maplibregl-canvas")) clicked.push(element.textContent || element.tagName);
      };
      document.addEventListener("click", record, true);
      return clicked;
    });
    await tap(triangle[0]!);
    // click은 touchend 바로 뒤에 온다. 없는 것을 확인하는 것이라 잠깐 기다린다.
    await page.waitForTimeout(500);
    expect(await outsideClicks.jsonValue()).toEqual([]);
    await expect(bar(page)).toBeHidden();
    await expect(zonePanel(page)).toBeVisible();
    await expect(zonePanel(page).getByRole("button", { name: "구역 2" })).toHaveAttribute("aria-pressed", "true");
    await zonePanel(page).getByRole("button", { name: "닫기" }).tap();
    await mapSettled(page);
    await expectSavedAt(page, triangle);
  });
});

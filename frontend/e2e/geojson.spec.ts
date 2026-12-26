/**
 * 개발 구역을 파일에서 가져오고 파일로 내보낸다.
 * 분석 정보, 지도 파일, 배경지도, 구역 분석은 모두 시험용 자료(data_status "simulated", 지어낸 유산 이름과 수치)다.
 * 가져오는 파일의 좌표와 이름도 지어낸 것이다. 새 탭(보고서)의 요청까지 가짜 자료로 답하도록 context에 건다.
 */
import { readFileSync } from "node:fs";
import { expect, test, type BrowserContext, type Download, type Locator, type Page } from "@playwright/test";
import type { ZoneAnalysis, ZoneRequest } from "../src/lib/api";
import { reportKo as reportMessages } from "../src/lib/report/messages.ko";
import { makeZoneAnalysis } from "../src/test-utils/api-fixtures";
import {
  BASEMAP_HOST,
  canvas,
  expectMapState,
  FAKE_STYLE,
  FIXTURE_META,
  serveAnalysisFixtures,
} from "./helpers";
import { decodePng, hexToRgb, isClose, type Rgb } from "./png";

const ZONE_LINE = hexToRgb("#0a6652");

/** 왼쪽 아래 점과 오른쪽 위 점으로 만든 시계 반대 방향 사각형 */
const square = (west: number, south: number, east: number, north: number) => [
  [west, south],
  [east, south],
  [east, north],
  [west, north],
  [west, south],
];

/** 약 1km 사각형 가운데에 약 500m 구멍. 그림의 세로줄이 선을 네 번 지난다. */
const OUTER = square(129.2, 35.85, 129.211, 35.859);
const HOLE = square(129.20275, 35.85225, 129.20825, 35.85675);

const feature = (geometry: unknown, properties: unknown) => ({ type: "Feature", properties, geometry });
const polygon = (...rings: unknown[]) => ({ type: "Polygon", coordinates: rings });

/** QGIS(GDAL)의 기본 출력처럼 `crs`가 CRS84인 파일: 구멍 있는 면, 두 조각, 너무 작은 면, 점 */
const MIXED = {
  type: "FeatureCollection",
  name: "e2e",
  crs: { type: "name", properties: { name: "urn:ogc:def:crs:OGC:1.3:CRS84" } },
  features: [
    feature(polygon(OUTER, HOLE), { name: "구멍 있는 부지" }),
    feature(
      { type: "MultiPolygon", coordinates: [[square(129.22, 35.85, 129.224, 35.854)], [square(129.23, 35.85, 129.234, 35.854)]] },
      { name: "두 조각" },
    ),
    feature(polygon(square(129.24, 35.85, 129.24001, 35.85001)), { name: "너무 작은 것" }),
    feature({ type: "Point", coordinates: [129.2, 35.85] }, { name: "점" }),
  ],
};

const HOLED_ONLY = { type: "FeatureCollection", features: [feature(polygon(OUTER, HOLE), { name: "구멍 있는 부지" })] };

const EPSG_5186 = {
  type: "FeatureCollection",
  crs: { type: "name", properties: { name: "urn:ogc:def:crs:EPSG::5186" } },
  features: [feature(polygon(square(407000, 369000, 408000, 370000)), { name: "투영 좌표" })],
};

const payload = (value: unknown, name = "zones.geojson") => ({
  name,
  mimeType: "application/geo+json",
  buffer: Buffer.from(JSON.stringify(value)),
});

/** 보낸 구역에 맞춘 시험용 응답. 분석 ID를 시험용 분석 정보와 맞춰 "이전 분석" 안내가 나오지 않게 한다. */
function analysisFor({ name, geometry }: ZoneRequest): ZoneAnalysis {
  const points = geometry.coordinates[0]!;
  const lons = points.map(([lon]) => lon);
  const lats = points.map(([, lat]) => lat);
  const bounds = [Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)] as const;
  const { zone } = makeZoneAnalysis();
  const center = { lon: (bounds[0] + bounds[2]) / 2, lat: (bounds[1] + bounds[3]) / 2 };
  return makeZoneAnalysis({ analysis: FIXTURE_META.analysis, zone: { ...zone, name, bounds, center } });
}

let requests: ZoneRequest[] = [];
/** 콘솔에 남은 모든 글 */
let consoleTexts: string[] = [];

async function serveFixtures(context: BrowserContext): Promise<void> {
  requests = [];
  consoleTexts = [];
  context.on("console", (message) => consoleTexts.push(message.text()));
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: FAKE_STYLE }));
  // helpers의 함수는 Page를 받지만 route만 쓴다. 새 탭의 요청까지 가로채려면 context에 걸어야 한다.
  await serveAnalysisFixtures(context as unknown as Page);
  await context.route(
    (url) => url.pathname === "/api/v1/zones/analyze",
    (route) => {
      const request = route.request().postDataJSON() as ZoneRequest;
      requests.push(request);
      return route.fulfill({ json: analysisFor(request) });
    },
  );
}

const zonePanel = (page: Page): Locator => page.getByRole("complementary", { name: "개발 구역" });
const importSection = (page: Page): Locator => zonePanel(page).getByRole("group", { name: "파일에서 가져오기" });
const list = (page: Page): Locator => zonePanel(page).getByRole("list", { name: "가져올 면" });
const results = (page: Page): Locator => page.getByRole("region", { name: "분석 결과" });
/** 화면 전체와 패널의 스크롤 영역에서 가로로 넘친 px */
const overflow = (page: Page): Promise<number[]> =>
  zonePanel(page).evaluate((node) => {
    const area = node.querySelector(":scope > div.overflow-y-auto")!;
    return [document.documentElement.scrollWidth - window.innerWidth, area.scrollWidth - area.clientWidth];
  });

async function openZonePanel(page: Page): Promise<void> {
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await expect(zonePanel(page)).toBeVisible();
}

async function openApp(page: Page): Promise<void> {
  await page.goto("/");
  await expectMapState(page, "ready");
  await openZonePanel(page);
}

/** 가져오기 칸을 펼치고 '파일 고르기'가 여는 파일 창에서 파일을 고른다. */
async function pickFile(page: Page, value: unknown, name?: string): Promise<void> {
  const toggle = zonePanel(page).getByRole("button", { name: "파일에서 가져오기" });
  if ((await toggle.getAttribute("aria-expanded")) === "false") await toggle.click();
  const chooser = page.waitForEvent("filechooser");
  await zonePanel(page).getByRole("button", { name: "파일 고르기" }).click();
  await (await chooser).setFiles(payload(value, name));
}

async function addFromList(page: Page): Promise<void> {
  await zonePanel(page).getByRole("button", { name: "선택한 구역 추가" }).click();
}

async function analyzeSelected(page: Page): Promise<void> {
  await zonePanel(page).getByLabel("개발 유형").selectOption("housing");
  await zonePanel(page).getByRole("button", { name: /^분석/ }).click();
  await expect(results(page)).toContainText("시험용 권고 문장입니다.");
}

async function receive(page: Page, button: string): Promise<Download> {
  const downloaded = page.waitForEvent("download");
  await zonePanel(page).getByRole("button", { name: button }).click();
  return downloaded;
}

interface Written {
  type: string;
  crs?: unknown;
  features: {
    properties: Record<string, unknown>;
    geometry: { type: string; coordinates: number[][][] };
  }[];
}

async function contents(download: Download): Promise<Written> {
  return JSON.parse(readFileSync(await download.path(), "utf-8")) as Written;
}

/** 세로 한 줄에서 구역 선의 색이 이어진 덩어리의 수 */
const runs = (colors: Rgb[]): number =>
  colors.reduce((count, color, index) => {
    const hit = isClose(color, ZONE_LINE, 30);
    const before = index > 0 && isClose(colors[index - 1]!, ZONE_LINE, 30);
    return hit && !before ? count + 1 : count;
  }, 0);

/** 지도 가운데를 지나는 세로 한 줄 */
async function mapColumn(page: Page): Promise<Rgb[]> {
  const box = (await canvas(page).boundingBox())!;
  const clip = { x: Math.round(box.x + box.width / 2), y: Math.round(box.y), width: 1, height: Math.round(box.height) };
  const image = decodePng(await page.screenshot({ clip, type: "png" }));
  return Array.from({ length: image.height }, (_, y) => image.pixel(0, y));
}

/** 보고서 지도 그림의 가운데 세로 한 줄 */
function pictureColumn(report: Page): Promise<Rgb[]> {
  return report.locator("figure img").evaluate(async (image: HTMLImageElement) => {
    await image.decode();
    const surface = document.createElement("canvas");
    surface.width = image.naturalWidth;
    surface.height = image.naturalHeight;
    const context = surface.getContext("2d")!;
    context.drawImage(image, 0, 0);
    const x = Math.floor(surface.width / 2);
    return Array.from({ length: surface.height }, (_, y) => {
      const pixel = context.getImageData(x, y, 1, 1).data;
      return { r: pixel[0]!, g: pixel[1]!, b: pixel[2]! };
    });
  });
}

/** 선택한 구역을 지도에서 크게 보고, 바깥 선 두 번과 구멍 선 두 번이 보일 때까지 기다린다. */
async function expectHoleOnMap(page: Page): Promise<void> {
  await zonePanel(page).getByRole("button", { name: "지도에서 보기" }).click();
  await expect.poll(async () => runs(await mapColumn(page)), { timeout: 20_000 }).toBe(4);
}

test.beforeEach(async ({ context }) => {
  await serveFixtures(context);
});

test("1. 파일에서 가져와 분석하고, 이 구역과 모든 구역을 내보낸다", async ({ page }) => {
  await openApp(page);
  await pickFile(page, MIXED);

  await expect(importSection(page).getByRole("status")).toHaveText("파일에서 면 4개를 찾았습니다.");
  await expect(zonePanel(page)).toContainText("면이 아니어서 건너뛴 것: 점 1개");
  await expect(zonePanel(page)).toContainText("남은 자리 10개 · 고른 것 3개");
  const checkbox = (name: string) => list(page).getByRole("checkbox", { name, exact: true });
  await expect(list(page).getByRole("checkbox")).toHaveCount(4);
  await expect(checkbox("구멍 있는 부지")).toBeChecked();
  await expect(checkbox("두 조각 (1)")).toBeChecked();
  await expect(checkbox("두 조각 (2)")).toBeChecked();
  await expect(checkbox("너무 작은 것")).toBeDisabled();
  await expect(list(page)).toContainText("면적이 100㎡보다 작습니다.");
  await expect(zonePanel(page).getByRole("button", { name: "구멍 있는 부지" })).toHaveCount(0);

  await addFromList(page);

  await expect(zonePanel(page).getByRole("heading", { level: 3, name: "선택한 구역" })).toBeFocused();
  await expect(importSection(page).getByRole("status")).toHaveText("구역 3개를 추가했습니다.");
  await expect(zonePanel(page).getByRole("button", { name: "구멍 있는 부지" })).toHaveAttribute("aria-pressed", "true");
  await expect(zonePanel(page)).toContainText("구역 3/10개");
  await expect(zonePanel(page)).toContainText("구멍이 있는 구역은 지도에서 모양을 고칠 수 없습니다.");
  await expect(zonePanel(page).getByRole("button", { name: "모양 고치기" })).toHaveCount(0);
  await expect(zonePanel(page)).toContainText("분석 결과 없이 모양과 조건만 내보냅니다.");

  await analyzeSelected(page);
  expect(requests[0]!.geometry.coordinates).toEqual([OUTER, HOLE]);

  const one = await receive(page, "이 구역 내보내기");
  expect(one.suggestedFilename()).toMatch(/^chigis-zones-\d{4}-\d{2}-\d{2}\.geojson$/);
  const single = await contents(one);
  expect(single.type).toBe("FeatureCollection");
  expect(single.crs).toBeUndefined();
  expect(single.features).toHaveLength(1);
  const exported = single.features[0]!;
  expect(exported.properties).toMatchObject({
    name: "구멍 있는 부지",
    source: "CHIGIS",
    development_type: "housing",
    building_area_m2: null,
    buffer_m: 500,
    analysis_id: FIXTURE_META.analysis.analysis_id,
    data_status: "simulated",
    risk_mean: 71.2,
    risk_max: 93.4,
    confidence_mean: 58,
    uncertainty_max: 22,
    overlapping_heritage_count: 1,
    notice: "참고 자료이며 법적 효력이 없습니다. 점수는 유산이 발견될 확률이 아닙니다.",
  });
  // 바깥 고리는 그대로(반대 방향), 구멍은 시계 방향
  expect(exported.geometry).toEqual({ type: "Polygon", coordinates: [OUTER, [...HOLE].reverse()] });

  const all = await contents(await receive(page, "모든 구역 내보내기"));
  expect(all.features.map((item) => [item.properties["name"], "risk_mean" in item.properties])).toEqual([
    ["구멍 있는 부지", true],
    ["두 조각 (1)", false],
    ["두 조각 (2)", false],
  ]);
  await expect(zonePanel(page)).toContainText("분석 결과가 없는 구역 2개는 모양과 조건만 내보냅니다.");
  await expect(zonePanel(page)).toContainText("구역 3개를 GeoJSON 파일로 내보냈습니다.");

  // 파일 이름, 구역 이름, 좌표는 주소와 콘솔에 남지 않는다.
  expect(new URL(page.url()).pathname + new URL(page.url()).search + new URL(page.url()).hash).toBe("/");
  const left = consoleTexts.join("\n");
  for (const secret of ["부지", "두 조각", "zones.geojson", "129.2"]) expect(left).not.toContain(secret);
});

test("2. 내보낸 파일을 다시 가져오면 이름, 모양, 조건이 같고 분석 결과는 가져오지 않는다", async ({ page }) => {
  await openApp(page);
  await pickFile(page, HOLED_ONLY);
  await addFromList(page);
  await zonePanel(page).getByLabel("건축면적(㎡)").fill("12,000");
  await zonePanel(page).getByLabel("주변 거리(m)").fill("700");
  await analyzeSelected(page);
  const download = await receive(page, "이 구역 내보내기");
  const file = readFileSync(await download.path());

  await pickFile(page, JSON.parse(file.toString("utf-8")), download.suggestedFilename());
  await expect(list(page)).toContainText("개발 조건도 가져옵니다.");
  await addFromList(page);

  await expect(zonePanel(page)).toContainText("구역 2/10개");
  await expect(zonePanel(page).getByLabel("개발 유형")).toHaveValue("housing");
  await expect(zonePanel(page).getByLabel("건축면적(㎡)")).toHaveValue("12000");
  await expect(zonePanel(page).getByLabel("주변 거리(m)")).toHaveValue("700");
  await expect(results(page)).toHaveCount(0);
  await zonePanel(page).getByRole("button", { name: /^분석/ }).click();
  await expect(results(page)).toContainText("시험용 권고 문장입니다.");
  expect(requests).toHaveLength(2);
  expect(requests[1]).toEqual({ ...requests[0]!, geometry: { type: "Polygon", coordinates: [OUTER, [...HOLE].reverse()] } });
});

test("3. 구멍은 저장하고 새로 고친 뒤에도 지도, 분석, 보고서에 그대로다", async ({ page }) => {
  await openApp(page);
  await pickFile(page, HOLED_ONLY);
  await addFromList(page);
  // 누르지 않아도 지도가 더한 구역으로 간다. 옮기기 전(시 전체)에는 구역이 몇 px라 선 네 줄이 보이지 않는다.
  await expect.poll(async () => runs(await mapColumn(page)), { timeout: 20_000 }).toBe(4);
  await expectHoleOnMap(page);

  await page.reload();
  await expectMapState(page, "ready");
  await openZonePanel(page);
  await expect(zonePanel(page).getByRole("button", { name: "구멍 있는 부지" })).toHaveAttribute("aria-pressed", "true");
  await expect(zonePanel(page)).toContainText("구멍이 있는 구역은 지도에서 모양을 고칠 수 없습니다.");
  await expectHoleOnMap(page);
  await analyzeSelected(page);
  expect(requests.at(-1)!.geometry.coordinates).toEqual([OUTER, HOLE]);

  const opened = page.context().waitForEvent("page");
  await page.getByRole("link", { name: reportMessages.link.label }).click();
  const report = await opened;
  await expect(report.getByRole("button", { name: reportMessages.screen.print })).toBeEnabled({ timeout: 30_000 });
  const stored = await report.evaluate(() => {
    const key = Object.keys(window.localStorage).find((item) => item.startsWith("chigis.report.v1."))!;
    const value = JSON.parse(window.localStorage.getItem(key)!) as {
      input: { zone: { geometry: { coordinates: number[][][] } }; request: { geometry: { coordinates: number[][][] } } };
    };
    return [value.input.zone.geometry.coordinates, value.input.request.geometry.coordinates];
  });
  expect(stored).toEqual([[OUTER, HOLE], [OUTER, HOLE]]);
  await expect.poll(async () => runs(await pictureColumn(report)), { timeout: 30_000 }).toBe(4);
});

test("4. 읽지 않는 파일은 이유를 알리고 그대로 두며, 390px에서도 패널이 닫히지 않고 넘치지 않는다", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openApp(page);
  await pickFile(page, EPSG_5186);

  await expect(zonePanel(page).getByRole("alert")).toContainText(
    "좌표계가 EPSG:5186인 파일은 읽지 않습니다. QGIS에서 EPSG:4326으로 내보내 주세요.",
  );
  await expect(zonePanel(page)).toContainText("아직 만든 구역이 없습니다");

  await pickFile(page, {
    type: "FeatureCollection",
    features: [
      feature(polygon(OUTER, HOLE), { name: "W".repeat(50) }),
      feature(polygon(square(126.9, 37.5, 126.91, 37.51)), { name: "아주긴이름".repeat(10) }),
    ],
  });
  await expect(list(page)).toContainText("경주시 밖에 있습니다.");
  await expect(zonePanel(page).getByRole("alert")).toHaveCount(0);
  expect(await overflow(page)).toEqual([0, 0]);
  expect(await list(page).evaluate((node) => node.scrollWidth - node.clientWidth)).toBe(0);

  await addFromList(page);

  // 좁은 화면에서도 패널은 닫히지 않고, 더한 수를 알리고, 바로 조건을 넣을 수 있다.
  await expect(zonePanel(page)).toBeVisible();
  await expect(importSection(page).getByRole("status")).toHaveText("구역 1개를 추가했습니다.");
  await expect(zonePanel(page).getByRole("heading", { level: 3, name: "선택한 구역" })).toBeFocused();
  await expect(zonePanel(page).getByLabel("개발 유형")).toBeVisible();
  expect(await overflow(page)).toEqual([0, 0]);
});

test("5. 360px에서 열 개가 차 있으면 목록을 보이되 더할 수 없고, 내보내기까지 넘치지 않는다", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await openApp(page);
  const ten = {
    type: "FeatureCollection",
    features: Array.from({ length: 12 }, (_, index) =>
      feature(polygon(square(129.2 + index * 0.01, 35.85, 129.204 + index * 0.01, 35.854)), {}),
    ),
  };
  await pickFile(page, ten);
  await expect(zonePanel(page)).toContainText("남은 자리 10개 · 고른 것 10개");
  expect(await overflow(page)).toEqual([0, 0]);
  await addFromList(page);
  await expect(zonePanel(page)).toContainText("구역 10/10개");

  await pickFile(page, ten);
  await expect(zonePanel(page)).toContainText("남은 자리가 없습니다. 구역을 하나 지운 뒤 추가해 주세요.");
  await expect(zonePanel(page).getByRole("button", { name: "선택한 구역 추가" })).toBeDisabled();
  await zonePanel(page).getByRole("button", { name: "모든 구역 내보내기" }).click();
  await expect(zonePanel(page)).toContainText("구역 10개를 GeoJSON 파일로 내보냈습니다.");
  expect(await overflow(page)).toEqual([0, 0]);
});

test("6. 키보드만으로 열고 고르고 더하고 내보낸다", async ({ page }) => {
  await openApp(page);
  // 파일 창을 가로채는 설정은 듣기를 건 뒤에 켜지므로, 키를 누르기 훨씬 전에 건다.
  const chooser = page.waitForEvent("filechooser");
  await zonePanel(page).getByRole("button", { name: "파일에서 가져오기" }).focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(zonePanel(page).getByRole("button", { name: "파일 고르기" })).toBeFocused();
  await page.keyboard.press("Enter");
  await (await chooser).setFiles(payload(HOLED_ONLY));

  await expect(list(page)).toBeVisible();
  // 고르기 버튼에서 목록의 칸, 추가 버튼 순서로 간다.
  await page.keyboard.press("Tab");
  await expect(list(page).getByRole("checkbox", { name: "구멍 있는 부지" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(zonePanel(page).getByRole("button", { name: "선택한 구역 추가" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(zonePanel(page).getByRole("heading", { level: 3, name: "선택한 구역" })).toBeFocused();

  const download = page.waitForEvent("download");
  await zonePanel(page).getByRole("button", { name: "이 구역 내보내기" }).focus();
  await page.keyboard.press("Enter");
  expect((await download).suggestedFilename()).toMatch(/^chigis-zones-.*\.geojson$/);
});

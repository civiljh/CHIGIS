import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, type Locator, type Page, type Route } from "@playwright/test";
import type { CellDetail, CellType, HeritageRef, HeritageTypeKey, LevelValue, Meta, MetricKey } from "../src/lib/api";
import { hexToRgb, isClose, readPixel, type Rgb } from "./png";

export const BASEMAP_HOST = "tiles.openfreemap.org";
/** 가짜 배경지도 스타일의 바탕색. 실제 대체 배경(#e9eef0)과 구별되도록 다른 색을 쓴다. */
export const FAKE_BACKGROUND = "#cfe3d4";
export const FALLBACK_BACKGROUND = "#e9eef0";

export const FAKE_STYLE = {
  version: 8,
  name: "e2e 가짜 배경지도",
  sources: {},
  layers: [{ id: "background", type: "background", paint: { "background-color": FAKE_BACKGROUND } }],
};

export type MapState = "loading" | "ready" | "fallback";

export function mapContainer(page: Page): Locator {
  return page.locator("[data-map-state]");
}

export async function expectMapState(page: Page, state: MapState): Promise<void> {
  await expect(mapContainer(page)).toHaveAttribute("data-map-state", state, { timeout: 30_000 });
}

/** 외부 배경지도 서버 대신 가짜 스타일을 돌려준다. 실제 인터넷에 의존하지 않기 위해서다. */
export async function useFakeBasemap(page: Page): Promise<void> {
  await page.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: FAKE_STYLE }));
}

export function isLocalRequest(route: Route, baseURL: string): boolean {
  return new URL(route.request().url()).origin === new URL(baseURL).origin;
}

/** 같은 출처(백엔드) 밖으로 나가는 요청을 모두 막는다. 같은 출처 요청은 앞서 등록한 가짜 응답에 넘긴다. 반환한 함수로 해제한다. */
export async function blockExternalRequests(page: Page, baseURL: string): Promise<() => Promise<void>> {
  const handler = (route: Route): Promise<void> =>
    isLocalRequest(route, baseURL) ? route.fallback() : route.abort("internetdisconnected");
  await page.route("**/*", handler);
  return () => page.unroute("**/*", handler);
}

/** 잡히지 않은 오류와 콘솔 오류를 모은다. 일부러 막은 요청의 "Failed to load resource"는 제외한다. */
export function collectErrors(page: Page): { pageErrors: string[]; consoleErrors: string[] } {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    const text = message.text();
    if (text.startsWith("Failed to load resource")) return;
    consoleErrors.push(text);
  });
  return { pageErrors, consoleErrors };
}

export function canvas(page: Page): Locator {
  return page.locator("canvas.maplibregl-canvas");
}

/** 지도 캔버스 위 한 점(가로 50%, 세로 60%)의 화면 색. 안내가 있는 위쪽과 조작 단추를 피한다. */
export async function canvasColor(page: Page): Promise<Rgb> {
  const box = await canvas(page).boundingBox();
  if (!box) throw new Error("지도 캔버스가 보이지 않습니다.");
  const x = Math.floor(box.x + box.width * 0.5);
  const y = Math.floor(box.y + box.height * 0.6);
  const png = await page.screenshot({ clip: { x, y, width: 2, height: 2 }, type: "png" });
  return readPixel(png, 0, 0);
}

export async function expectCanvasColor(page: Page, hex: string): Promise<void> {
  const expected = hexToRgb(hex);
  await expect
    .poll(async () => isClose(await canvasColor(page), expected), {
      message: `지도 캔버스 색이 ${hex}이어야 합니다`,
      timeout: 15_000,
    })
    .toBe(true);
}

/** 상태 표시줄의 축척 글자(예: 1:221,000) */
export function scaleText(page: Page): Locator {
  return page.getByRole("contentinfo").getByText(/^1:[\d,]+$/);
}

/** 축척 분모 N. 숫자가 작을수록 더 확대된 상태다. */
export async function scaleDenominator(page: Page): Promise<number> {
  const text = await scaleText(page).innerText();
  return Number(text.replace("1:", "").replaceAll(",", ""));
}

/** 확대·축소 애니메이션이 끝나 축척이 더 바뀌지 않을 때까지 기다린 뒤 축척 분모를 돌려준다. */
export async function settledScale(page: Page): Promise<number> {
  let previous = await scaleDenominator(page);
  for (let attempt = 0; attempt < 20; attempt += 1) {
    await page.waitForTimeout(400);
    const current = await scaleDenominator(page);
    if (current === previous) return current;
    previous = current;
  }
  throw new Error("축척이 안정되지 않습니다.");
}

/** 상태 표시줄의 좌표 조각 전체(예: "중심 경도 129.22470 위도 35.85620") */
export function coordinateText(page: Page): Locator {
  return page.getByRole("contentinfo").locator("div").filter({ hasText: /^(커서|중심)/ }).first();
}

// ── 분석 결과 시험용 자료 ─────────────────────────────────────────────
// 분석 API와 지도 파일을 e2e/fixtures의 자료(생성: fixtures/generate.py)로 대신한다.
// 실제 분석 결과가 아니다(data_status "simulated"). 다른 화면 시험에서도 가져다 쓴다.

const fixture = (name: string): Buffer => readFileSync(fileURLToPath(new URL(`./fixtures/${name}`, import.meta.url)));
const fixtureJson = <T>(name: string): T => JSON.parse(fixture(name).toString("utf-8")) as T;

type Box = readonly [west: number, south: number, east: number, north: number];

export interface FixtureCell {
  cell_id: string;
  e: number;
  n: number;
  bounds: Box;
  values: Record<MetricKey | "environment" | HeritageTypeKey, number>;
}

export const FIXTURE_META = fixtureJson<Meta>("meta.json");
export const FIXTURE_CELLS = fixtureJson<{ cells: FixtureCell[]; excluded: Box[] }>("cells.json");

const inside = ([west, south, east, north]: Box, lon: number, lat: number): boolean =>
  lon >= west && lon < east && lat >= south && lat < north;

export function fixtureCell(i: number, j: number): FixtureCell {
  const cell = FIXTURE_CELLS.cells.find((item) => item.e === 10000 + i && item.n === 17000 + j);
  if (!cell) throw new Error(`시험용 격자가 없습니다: ${i}, ${j}`);
  return cell;
}

/** 격자의 가운데 좌표 */
export function centerOf(cell: { bounds: Box }): { lon: number; lat: number } {
  const [west, south, east, north] = cell.bounds;
  return { lon: (west + east) / 2, lat: (south + north) / 2 };
}

function levelValue(metric: MetricKey, score: number): LevelValue {
  const classes = FIXTURE_META.metrics.find((item) => item.key === metric)!.classes;
  const found = [...classes].reverse().find((item) => score >= item.min) ?? classes[0]!;
  return { score, level: found.level, label: found.label };
}

const HERITAGE: HeritageRef = {
  code: "00000000000000001",
  name: "시험용 유산 1",
  designation: "사적",
  zone: "designated",
  type: "tomb",
  era: null,
};

function cellDetail(cell: FixtureCell): CellDetail {
  const { values } = cell;
  const overlaps = cell.e === 10002 && cell.n === 17004;
  const types: CellType[] = FIXTURE_META.heritage_types
    .map((type) => ({
      key: type.key,
      name: type.name,
      ...levelValue("risk", values[type.key]),
      site_count: type.site_count,
      small_sample: type.small_sample,
      components: [{ key: "proximity" as const, name: "근접도", score: values[type.key], nearest_site_m: 1200, decay_m: 2000 }],
    }))
    .sort((a, b) => b.score - a.score);
  const [west, south, east, north] = cell.bounds;
  return {
    cell_id: cell.cell_id,
    analysis: FIXTURE_META.analysis,
    center: centerOf(cell),
    polygon: { type: "Polygon", coordinates: [[[west, south], [east, south], [east, north], [west, north], [west, south]]] },
    risk: { ...levelValue("risk", values.risk), dominant_type: types[0]!.key },
    environment: levelValue("risk", values.environment),
    confidence: {
      ...levelValue("confidence", values.confidence),
      deductions: ["survey_history", "geology", "history_map", "tree", "built", "distance"].map((key, index) => ({
        key,
        label: "시험용 감점",
        points: index === 5 ? 100 - values.confidence : 0,
        scope: index < 3 ? ("city" as const) : ("cell" as const),
      })),
    },
    uncertainty: levelValue("uncertainty", values.uncertainty),
    types,
    terrain: [{ key: "elevation_m", name: "표고", value: 40, unit: "m", source_id: "e2e_fixture" }],
    missing_inputs: [],
    heritage: overlaps
      ? { overlaps: [HERITAGE], nearest: { ...HERITAGE, distance_m: 0 } }
      : { overlaps: [], nearest: { ...HERITAGE, distance_m: 1234 } },
    warnings: [],
    limitations: ["시험용 한계 문장입니다."],
    source_ids: ["e2e_fixture"],
  };
}

const apiError = (route: Route, status: number, code: string, message: string): Promise<void> =>
  route.fulfill({ status, json: { error: { code, message, details: null } } });

function cellAt(route: Route): Promise<void> {
  const url = new URL(route.request().url());
  const lon = Number(url.searchParams.get("lon"));
  const lat = Number(url.searchParams.get("lat"));
  if (FIXTURE_CELLS.excluded.some((box) => inside(box, lon, lat))) {
    return apiError(route, 404, "water_cell", "수면이라 분석하지 않은 위치입니다.");
  }
  const cell = FIXTURE_CELLS.cells.find((item) => inside(item.bounds, lon, lat));
  if (!cell) return apiError(route, 404, "outside_study_area", "경주시 경계 밖의 위치입니다.");
  return route.fulfill({ json: cellDetail(cell) });
}

/** 지도 파일. PMTiles는 범위 요청(206)으로 읽는다. */
function tileFile(route: Route): Promise<void> {
  const name = new URL(route.request().url()).pathname.replace("/tiles/", "");
  const body = fixture(name);
  const contentType = name.endsWith(".geojson") ? "application/geo+json" : "application/octet-stream";
  const range = /^bytes=(\d+)-(\d+)$/.exec(route.request().headers()["range"] ?? "");
  if (!range) return route.fulfill({ status: 200, body, headers: { "Content-Type": contentType, "Accept-Ranges": "bytes" } });
  const start = Number(range[1]);
  const end = Math.min(Number(range[2]), body.length - 1);
  return route.fulfill({
    status: 206,
    body: body.subarray(start, end + 1),
    headers: {
      "Content-Type": contentType,
      "Content-Range": `bytes ${start}-${end}/${body.length}`,
      "Accept-Ranges": "bytes",
    },
  });
}

export type MetaMode = "ready" | "not_ready" | "offline";

export interface AnalysisFixtures {
  /** 다음 요청부터 분석 정보의 응답을 바꾼다 */
  setMeta: (mode: MetaMode) => void;
  /** 다음 요청부터 격자 타일 요청을 실패시키거나 되돌린다 */
  setTiles: (ok: boolean) => void;
}

/** 분석 정보, 격자 상세, 지도 파일, 서버 상태를 시험용 자료로 답한다. */
export async function serveAnalysisFixtures(page: Page, initial: MetaMode = "ready"): Promise<AnalysisFixtures> {
  let meta = initial;
  let tiles = true;
  const at = (path: string) => (url: URL) => url.pathname === path;

  await page.route(at("/api/v1/health"), (route) =>
    route.fulfill({ json: { status: "ok", app: "chigis", version: "0.1.0", data_ready: true } }),
  );
  await page.route(at("/api/v1/meta"), (route) => {
    if (meta === "offline") return route.abort("connectionrefused");
    if (meta === "not_ready") {
      return apiError(route, 503, "data_not_ready", "분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.");
    }
    return route.fulfill({ json: FIXTURE_META });
  });
  await page.route(at("/api/v1/cells/at"), cellAt);
  await page.route(
    (url) => url.pathname.startsWith("/tiles/"),
    (route) => (!tiles && route.request().url().includes("grid.pmtiles") ? route.fulfill({ status: 500 }) : tileFile(route)),
  );
  return {
    setMeta: (mode) => (meta = mode),
    setTiles: (ok) => (tiles = ok),
  };
}

/** 분석 자료가 없는 서버처럼 답한다. 배경지도만 보는 시험이 저장소의 자료 상태에 기대지 않게 한다. */
export async function serveNoAnalysis(page: Page): Promise<void> {
  await serveAnalysisFixtures(page, "not_ready");
}

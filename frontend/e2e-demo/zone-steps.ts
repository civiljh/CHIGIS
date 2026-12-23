/**
 * 시연 5–7: 지도에 가상의 개발 구역을 그리고, 개발 조건을 넣어 분석하고, 모양을 고쳐 다시 분석한다.
 * 덧붙여 지정유산과 겹치는 구역과 견준다. 분석 응답은 읽기만 하고 바꾸지 않는다.
 * 구역 좌표와 개발 조건은 실제 개발 계획과 관계없는 가상의 값이다.
 */
import { expect, type Page } from "@playwright/test";
import { canvas, scaleDenominator, settledScale } from "../e2e/helpers";
import type { Meta, ZoneAnalysis, ZoneRequest } from "../src/lib/api";
import {
  calibrate,
  centerOn,
  expectOnMap,
  mapSettled,
  screenPoint,
  zoomTo,
  type ScreenPoint,
  type ToScreen,
} from "./map";
import { STALE_TEXT, expectZoneResult, selectedZone, zonePanel, zoneResult } from "./zone-result";

type LonLatPair = readonly [lon: number, lat: number];

/** 외동읍 쪽의 가상 구역: 가운데 129.28083, 35.72226, 약 450m × 350m(남서, 남동, 북동, 북서) */
const CENTER = { lon: 129.28083, lat: 35.72226 };
const CORNERS: readonly LonLatPair[] = [
  [129.278338, 35.720683],
  [129.283322, 35.720683],
  [129.283322, 35.723837],
  [129.278338, 35.723837],
];
/** 구역이 화면에서 백 화소 넘게 보이는 축척 */
const ZONE_SCALE = 10_000;
export const ZONE_NAME = "가상 구역";

/** 견줄 곳: 첨성대 부근의 지정구역과 겹치는 300m × 300m */
export const COMPARE_NAME = "가상 비교 구역";
const COMPARE = { name: COMPARE_NAME, lon: "129.21903", lat: "35.8347", side: "300" };

/** 화면에 넣는 개발 조건(가상의 값). 시연 대본에 같은 값을 적는다. */
const CONDITIONS = {
  "건축면적(㎡)": "18000",
  "도로·기반시설 면적(㎡)": "9000",
  "지상 층수": "15",
  "지하 층수": "2",
  "굴착 깊이(m)": "8",
};
const SENT_CONDITIONS: ZoneRequest["conditions"] = {
  development_type: "housing",
  building_area_m2: 18000,
  infrastructure_area_m2: 9000,
  floors_above: 15,
  floors_below: 2,
  excavation_depth_m: 8,
};

const drawingBar = (page: Page) => page.getByRole("region", { name: "그리기 안내" });

interface SavedZone {
  name: string;
  geometry: { coordinates: [number, number][][] };
}

/** 이 브라우저에 저장한 구역 */
const savedZones = (page: Page): Promise<SavedZone[]> =>
  page.evaluate(() => (JSON.parse(window.localStorage.getItem("chigis.zones.v1") ?? '{"zones":[]}') as { zones: SavedZone[] }).zones);

/** 저장한 구역의 바깥 고리(닫는 점 포함) */
async function savedRing(page: Page, name: string): Promise<[number, number][]> {
  const zone = (await savedZones(page)).find((item) => item.name === name);
  if (!zone) throw new Error(`저장한 구역에 "${name}"이 없습니다.`);
  return zone.geometry.coordinates[0]!;
}

const rounded = (toScreen: ToScreen, [lon, lat]: LonLatPair): ScreenPoint => {
  const { x, y } = toScreen(lon, lat);
  return { x: Math.round(x), y: Math.round(y) };
};

/** 저장한 꼭짓점이 그 화면 점들과 하나씩, 2화소 안에서 같은지 */
function expectAt(vertices: readonly LonLatPair[], points: readonly ScreenPoint[], toScreen: ToScreen): void {
  const shown = vertices.map(([lon, lat]) => toScreen(lon, lat));
  expect(shown, JSON.stringify(shown)).toHaveLength(points.length);
  for (const point of points) {
    const near = shown.filter(({ x, y }) => Math.abs(x - point.x) <= 2 && Math.abs(y - point.y) <= 2);
    expect(near, `화면 점 (${point.x}, ${point.y}), 저장 ${JSON.stringify(shown)}`).toHaveLength(1);
  }
}

const sameVertex = (a: LonLatPair, b: LonLatPair): boolean => Math.abs(a[0] - b[0]) < 1e-8 && Math.abs(a[1] - b[1]) < 1e-8;

/** 그리기나 편집을 시작한 뒤 지도가 준비될 때까지 기다리고, 그때의 좌표–화면 대응을 구한다. */
async function startMapTool(page: Page, button: string): Promise<ToScreen> {
  await zonePanel(page).getByRole("button", { name: button, exact: true }).click();
  await expect(drawingBar(page)).toBeVisible();
  await expect(canvas(page)).toBeFocused();
  await mapSettled(page);
  return calibrate(page);
}

async function finishMapTool(page: Page, button: string): Promise<void> {
  await drawingBar(page).getByRole("button", { name: button, exact: true }).click();
  await expect(drawingBar(page)).toBeHidden();
  await mapSettled(page);
}

async function renameSelected(page: Page, name: string): Promise<void> {
  const panel = zonePanel(page);
  await panel.getByRole("button", { name: "이름 바꾸기", exact: true }).click();
  await panel.getByRole("textbox", { name: "구역 이름", exact: true }).fill(name);
  await panel.getByRole("button", { name: "저장", exact: true }).click();
  await expect(panel.getByRole("button", { name, exact: true })).toHaveAttribute("aria-pressed", "true");
}

/** 5. 외동읍 쪽으로 옮겨 네 모서리를 누르고, 저장한 꼭짓점이 누른 자리와 같은지 본다. */
export async function drawDemoZone(page: Page): Promise<void> {
  await page.getByRole("button", { name: "전체 보기", exact: true }).click();
  await expect.poll(() => scaleDenominator(page)).toBeGreaterThan(100_000);
  await page.getByRole("banner").getByRole("button", { name: "개발 구역", exact: true }).click();
  await expect(zonePanel(page)).toBeVisible();
  await mapSettled(page);
  await zoomTo(page, CENTER.lon, CENTER.lat, ZONE_SCALE);
  await centerOn(page, CENTER.lon, CENTER.lat);

  const toScreen = await startMapTool(page, "다각형 그리기");
  const pressed = CORNERS.map((corner) => rounded(toScreen, corner));
  for (const point of pressed) {
    await expectOnMap(page, point);
    await page.mouse.click(point.x, point.y);
  }
  await finishMapTool(page, "그리기 완료");

  const zones = await savedZones(page);
  expect(zones).toHaveLength(1);
  const ring = zones[0]!.geometry.coordinates[0]!;
  expect(ring).toHaveLength(5);
  expect(ring[4]).toEqual(ring[0]);
  expectAt(ring.slice(0, 4), pressed, toScreen);

  await renameSelected(page, ZONE_NAME);
  expect((await savedZones(page)).map((zone) => zone.name)).toEqual([ZONE_NAME]);
  await expect(selectedZone(page).getByText("화면 계산값", { exact: true })).toBeVisible();
}

export interface Analyzed {
  analysis: ZoneAnalysis;
  request: ZoneRequest;
}

async function pressAnalyze(page: Page): Promise<Analyzed> {
  const [response] = await Promise.all([
    page.waitForResponse(
      (reply) => new URL(reply.url()).pathname === "/api/v1/zones/analyze" && reply.request().method() === "POST",
    ),
    selectedZone(page).getByRole("button", { name: "분석하기", exact: true }).click(),
  ]);
  expect(response.status()).toBe(200);
  return {
    analysis: (await response.json()) as ZoneAnalysis,
    request: response.request().postDataJSON() as ZoneRequest,
  };
}

/** 선택한 구역에 가상의 개발 조건을 넣고 분석한다. 보낸 요청이 넣은 값과 같은지 본다. */
async function enterAndAnalyze(page: Page, name: string): Promise<Analyzed> {
  const chosen = selectedZone(page);
  await chosen.getByLabel("개발 유형", { exact: true }).selectOption({ label: "주택" });
  for (const [label, text] of Object.entries(CONDITIONS)) await chosen.getByLabel(label, { exact: true }).fill(text);
  await expect(chosen.getByLabel("주변 거리(m)", { exact: true })).toHaveValue("500");
  const analyzed = await pressAnalyze(page);
  expect(analyzed.request).toEqual({
    name,
    geometry: { type: "Polygon", coordinates: [await savedRing(page, name)] },
    buffer_m: 500,
    conditions: SENT_CONDITIONS,
  });
  return analyzed;
}

/** 6. 그린 구역에 개발 조건을 넣고 분석한다. */
export function analyzeDemoZone(page: Page): Promise<Analyzed> {
  return enterAndAnalyze(page, ZONE_NAME);
}

/** 7. 구역 안과 주변의 결과가 응답과 같고, 대본이 말하는 전제가 맞는지 본다. */
export async function checkDemoResult(page: Page, { analysis }: Analyzed, meta: Meta): Promise<void> {
  await expectZoneResult(page, analysis, meta);
  const { heritage, inside, surroundings, impact, recommendation } = analysis;
  // 대본의 이야기: 지정유산과 겹치지 않고, 안이 주변보다 높지만 배치로 피할 수 있다.
  expect({
    overlaps: heritage.overlaps.length,
    higherThanAround: inside.risk.mean > (surroundings.risk?.mean ?? Number.NaN),
    avoidable: impact.avoidable_by_layout,
    recommendation: recommendation.key,
    excavation: impact.excavation_area_m2,
    volume: impact.excavation_volume_m3,
  }).toEqual({
    overlaps: 0,
    higherThanAround: true,
    avoidable: true,
    recommendation: "onsite_review_first",
    excavation: 27_000,
    volume: 216_000,
  });
}

/** 7-1. 북동쪽 꼭짓점을 끌어 옮기면 이전 결과라고 알리고, 다시 분석하면 새 응답을 보인다. 그 응답을 돌려준다. */
export async function editAndReanalyze(page: Page, first: Analyzed, meta: Meta): Promise<Analyzed> {
  const before = (await savedRing(page, ZONE_NAME)).slice(0, -1);
  const corner = before.reduce((best, vertex) => (vertex[0] + vertex[1] > best[0] + best[1] ? vertex : best));

  const toScreen = await startMapTool(page, "모양 고치기");
  const from = rounded(toScreen, corner);
  const to = { x: from.x + 60, y: from.y - 45 };
  await expectOnMap(page, from);
  await expectOnMap(page, to);
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(to.x, to.y, { steps: 10 });
  await page.mouse.up();
  await finishMapTool(page, "편집 완료");

  const after = (await savedRing(page, ZONE_NAME)).slice(0, -1);
  expect(after).toHaveLength(4);
  const moved = after.filter((vertex) => !before.some((old) => sameVertex(old, vertex)));
  expect(moved, "옮긴 꼭짓점 하나만 바뀝니다").toHaveLength(1);
  expectAt(moved, [to], toScreen);

  const result = zoneResult(page);
  await expect(result.getByText(STALE_TEXT, { exact: true })).toBeVisible();
  await expect(result.getByText("이전 결과", { exact: true })).toBeVisible();
  await expect(result.locator("[data-stale]")).toHaveAttribute("data-stale", "true");
  await expect(selectedZone(page).getByText("화면 계산값", { exact: true })).toBeVisible();

  const second = await pressAnalyze(page);
  expect(second.request).toEqual({ ...first.request, geometry: { type: "Polygon", coordinates: [await savedRing(page, ZONE_NAME)] } });
  // 새 결과가 앞의 것과 달라야, 화면이 앞의 값을 그대로 두는 것을 잡는다.
  expect(second.analysis.zone.area_m2).toBeGreaterThan(first.analysis.zone.area_m2);
  await expectZoneResult(page, second.analysis, meta);
  return second;
}

/** 덧붙임: 좌표로 만든 지정구역 겹침 구역은 의견이 다르고, 겹치는 지정유산을 보인다. 그 분석을 돌려준다. */
export async function compareWithHeritage(page: Page, first: Analyzed, meta: Meta): Promise<Analyzed> {
  const panel = zonePanel(page);
  await panel.getByRole("button", { name: "좌표로 만들기" }).click();
  for (const [label, text] of [
    ["중심 경도", COMPARE.lon],
    ["중심 위도", COMPARE.lat],
    ["가로(동서, m)", COMPARE.side],
    ["세로(남북, m)", COMPARE.side],
  ] as const) {
    await panel.getByRole("textbox", { name: label, exact: true }).fill(text);
  }
  await panel.getByRole("button", { name: "사각형 만들기", exact: true }).click();
  await renameSelected(page, COMPARE.name);

  const compared = await enterAndAnalyze(page, COMPARE.name);
  const { analysis } = compared;
  expect(analysis.heritage.overlaps.length).toBeGreaterThan(0);
  expect(analysis.recommendation.key).toBe("consult_first");
  await expectZoneResult(page, analysis, meta);
  await expect(zoneResult(page).getByText(first.analysis.recommendation.text, { exact: true })).toHaveCount(0);

  // 겹치는 곳을 지도에서도 본다.
  await panel.getByRole("button", { name: "지도에서 보기", exact: true }).click();
  await expect.poll(() => scaleDenominator(page)).toBeLessThan(50_000);
  await settledScale(page);
  await expectOnMap(page, await screenPoint(page, Number(COMPARE.lon), Number(COMPARE.lat)));
  return compared;
}

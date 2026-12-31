/**
 * 시연 순서(기획서 11장)의 1–3단계. 시험 하나가 차례로 부른다. 주소로 찾기(1-1)는 `address-steps.ts`,
 * 과거 지도 중첩(4)은 `history-steps.ts`, 구역 단계(5–7)는 `zone-steps.ts`, 보고서 단계(8)는 `report-steps.ts`,
 * 덧붙임의 구역 비교는 `compare-steps.ts`, 유산의 관계는 `graph-steps.ts`에 있다.
 */
import { expect, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { canvas, scaleDenominator, type MapState } from "../e2e/helpers";
import type { Rgb } from "../e2e/png";
import type { CellDetail, Captured, Meta } from "../src/lib/api";
import {
  cellPanel,
  expectConfidence,
  expectLimitsAndSources,
  expectMissingInputs,
  expectSummary,
  expectTerrain,
  expectTypes,
  setOpen,
  typeButton,
} from "./cell-panel";
import { STATUS_TEXT, dateText, intervalText, percentText, scoreText } from "./format";
import { mapPosition, meanMapColor, openMap, screenPoint, zoomTo } from "./map";

/** 첨성대 부근. 지정구역 안이라 위험도가 높게 나오는 곳을 보인다. */
export const HIGH_CELL = { lon: 129.21903, lat: 35.8347 };
/** 감포 쪽. 위험도는 낮지만 근거가 약한 곳을 보인다. */
const WEAK_CELL = { lon: 129.503134, lat: 35.823869 };
/** 격자 한 칸(100m)이 30화소 넘게 보이는 축척 */
const CELL_SCALE = 10_000;

export async function getJson<T>(request: APIRequestContext, path: string): Promise<T> {
  const response = await request.get(path);
  expect(response.ok(), `${path} → ${response.status()}`).toBe(true);
  return (await response.json()) as T;
}

export const cellAt = (request: APIRequestContext, { lon, lat }: { lon: number; lat: number }) =>
  getJson<CellDetail>(request, `/api/v1/cells/at?lon=${lon}&lat=${lat}`);

/**
 * 저장해 둔 언어가 없으면 화면은 영어다. 스위치를 한 번 누르면 지도를 다시 만들지 않고, 위치와 축척도 그대로인 채
 * 한국어가 된다.
 */
async function switchToKorean(page: Page): Promise<void> {
  const html = page.locator("html");
  const title = page.getByRole("banner").getByRole("heading", { level: 1 });
  await expect(html).toHaveAttribute("lang", "en");
  await expect(page).toHaveTitle("CHIGIS · Gyeongju Preliminary Cultural Heritage Risk Assessment GIS");
  await expect(title).toContainText("Gyeongju preliminary heritage review");
  const toggle = page.getByRole("switch", { name: "EN KO 한국어 (Korean)", exact: true });
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  const position = await mapPosition(page);
  const map = await canvas(page).elementHandle();
  if (!map) throw new Error("지도 캔버스가 없습니다.");

  await toggle.click();

  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await expect(html).toHaveAttribute("lang", "ko");
  await expect(page).toHaveTitle("CHIGIS · 경주시 문화유산 사전 검토");
  await expect(title).toContainText("경주시 문화유산 사전 검토");
  await expect(page.getByRole("list", { name: "종합 위험도 범례" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Overall risk legend" })).toHaveCount(0);
  // 처음 화면에서는 지도를 새로 만들어도 위치가 같으므로, 같은 그림판이 남아 있는지도 본다.
  expect(await map.evaluate((element) => element.isConnected)).toBe(true);
  expect(await mapPosition(page)).toBe(position);
}

/** 1. 영어로 열린 화면을 한국어로 바꾼다. 경주시 전체 지도가 보이고, 어떤 분석 결과를 보는지 적혀 있다. */
export async function openCity(page: Page, meta: Meta, mapState: MapState): Promise<void> {
  await openMap(page, mapState);
  await switchToKorean(page);
  if (mapState === "fallback") {
    await expect(page.getByText("배경지도 서버에 연결할 수 없어 기본 배경으로 표시합니다.", { exact: false })).toBeVisible();
  }

  // 분석 범위의 남서쪽과 북동쪽 끝이 지도 안에 있다(여유 8화소).
  const box = await canvas(page).boundingBox();
  if (!box) throw new Error("지도 캔버스가 보이지 않습니다.");
  const [west, south, east, north] = meta.study_area.bounds;
  for (const [lon, lat] of [
    [west, south],
    [east, north],
  ] as const) {
    const corner = await screenPoint(page, lon, lat);
    expect(corner.x).toBeGreaterThan(box.x - 8);
    expect(corner.x).toBeLessThan(box.x + box.width + 8);
    expect(corner.y).toBeGreaterThan(box.y - 8);
    expect(corner.y).toBeLessThan(box.y + box.height + 8);
  }

  const statusBar = page.getByRole("contentinfo");
  const { analysis } = meta;
  await expect(statusBar).toContainText(`분석 ${analysis.analysis_id} · ${dateText(analysis.created_at)}`);
  await expect(statusBar).toContainText(STATUS_TEXT[analysis.data_status]);
  await expect(statusBar).toContainText("분석 데이터 준비됨");
}

/**
 * 지도 가운데의 평균색이 그 지표의 색 계열인지. 색 값이 아니라 계열로 봐서 색을 다듬어도 깨지지 않는다.
 * 세 계열은 서로 겹치지 않게 둔다. 겹치면 아직 다시 그리지 않은 앞 지표의 화면으로도 통과한다.
 */
const VIEWS: readonly { name: string; description: string; family: string; isFamily: (color: Rgb) => boolean }[] = [
  {
    name: "종합 위험도",
    description: "3km 안에 알려진 유산이 없는 곳은",
    family: "주황",
    isFamily: ({ r, g, b }) => r - b >= 30 && r > g && g > b,
  },
  {
    name: "데이터 신뢰도",
    description: "얼마나 갖춰지고 충실한지",
    family: "파랑",
    isFamily: ({ r, g, b }) => b - r >= 30 && b >= g && g > r,
  },
  {
    name: "예측 불확실성",
    description: "순위가 흔들리는 정도입니다",
    family: "보라",
    isFamily: ({ r, g, b }) => r - g >= 10 && b - g >= 10,
  },
];

export const layersPanel = (page: Page) => page.getByRole("complementary", { name: "레이어" });

/** 2. 세 지표를 바꾸면 범례 이름, 설명, 지도의 색이 함께 바뀐다. */
export async function switchMetrics(page: Page): Promise<void> {
  const panel = layersPanel(page);
  for (const view of VIEWS) {
    await panel.getByRole("radio", { name: view.name, exact: true }).check();
    await expect(page.getByRole("list", { name: `${view.name} 범례` })).toBeVisible();
    await expect(panel).toContainText(view.description);
    for (const other of VIEWS.filter((item) => item !== view)) {
      await expect(page.getByRole("list", { name: `${other.name} 범례` })).toHaveCount(0);
      await expect(panel).not.toContainText(other.description);
    }
    let color: Rgb | undefined;
    await expect
      .poll(
        async () => {
          color = await meanMapColor(page);
          return view.isFamily(color) ? view.family : JSON.stringify(color);
        },
        { message: `지도 가운데의 색이 ${view.family} 계열이어야 합니다` },
      )
      .toBe(view.family);
  }
  // 다음 단계는 다시 종합 위험도에서 시작한다.
  await panel.getByRole("radio", { name: "종합 위험도", exact: true }).check();
}

/** 그 격자의 가운데를 확대해 누르고, 패널이 그 격자를 보이는지 확인한다. */
export async function chooseCell(page: Page, cell: CellDetail): Promise<Locator> {
  const point = await zoomTo(page, cell.center.lon, cell.center.lat, CELL_SCALE);
  await page.mouse.click(point.x, point.y);
  const panel = cellPanel(page);
  await expect(panel.getByText(cell.cell_id, { exact: true })).toBeVisible();
  return panel;
}

/** 3-1. 첨성대 부근 격자: 세 지표와 근거가 API 응답과 같다. */
export async function inspectHighCell(page: Page, request: APIRequestContext, meta: Meta): Promise<void> {
  const cell = await cellAt(request, HIGH_CELL);
  const panel = await chooseCell(page, cell);
  await expectSummary(panel, cell);
  await expectTypes(panel, cell);
  await expectConfidence(panel, cell);
  await expectTerrain(panel, cell, meta);
  await expectMissingInputs(panel, cell);
  await expectLimitsAndSources(panel, cell, meta);
}

/** 3-2. 감포 쪽 격자: 위험도는 낮지만 근거가 약하다는 것을 안내와 한계로 보인다. */
export async function inspectWeakCell(page: Page, request: APIRequestContext, meta: Meta): Promise<void> {
  const cell = await cellAt(request, WEAK_CELL);
  expect(
    {
      far: cell.warnings.some((warning) => warning.code === "far_from_known_sites"),
      riskBelowEnvironment: cell.risk.level < cell.environment.level,
    },
    "시연 위치의 전제(알려진 유산에서 멀고, 위험도가 환경 유사도보다 낮은 등급)가 바뀌었습니다",
  ).toEqual({ far: true, riskBelowEnvironment: true });

  await page.getByRole("button", { name: "전체 보기", exact: true }).click();
  await expect.poll(() => scaleDenominator(page)).toBeGreaterThan(100_000);
  const panel = await chooseCell(page, cell);
  await expectSummary(panel, cell);

  // 알려진 유산에서 먼 격자는 환경 유사도를 쓰는 첫 유형을 저절로 펼쳐 근거를 보인다.
  const type = cell.types.find((item) => item.components.some((component) => component.key === "environment"));
  if (!type) throw new Error("환경 유사도를 쓰는 유형이 없습니다.");
  await expect(typeButton(panel, type)).toHaveAttribute("aria-expanded", "true");
  const content = panel.locator(`#evidence-type-${type.key}-content`);
  await expect(content).toContainText("가까이에 알려진 유산이 없다는 이유로 낮아진 점수일 수 있습니다. 환경 유사도를 함께 보세요.");
  const environment = type.components.find((component) => component.key === "environment");
  await expect(content).toContainText(`환경 유사도 ${scoreText(environment?.score ?? Number.NaN)}`);

  await expectConfidence(panel, cell);
  await expectLimitsAndSources(panel, cell, meta);
  await setOpen(typeButton(panel, type), false);
}

async function expectCaptured(cell: Locator, captured: Captured): Promise<void> {
  if (captured.site_percent !== null) await expect(cell).toContainText(percentText(captured.site_percent));
  if (captured.low !== null && captured.high !== null) await expect(cell).toContainText(intervalText(captured.low, captured.high));
}

export function captured(list: readonly Captured[] | undefined, areaPercent: number): Captured {
  const found = list?.find((item) => item.area_percent === areaPercent);
  if (!found) throw new Error(`검증 결과에 상위 ${areaPercent}% 면적의 값이 없습니다.`);
  return found;
}

function tableRow(table: Locator, header: string): Locator {
  return table.getByRole("row").filter({ has: table.page().getByRole("rowheader", { name: header, exact: true }) });
}

/** 3-3. "정보"의 "한계점"에 있는 검증 방법과 결과가 분석 정보의 수치와 같다. 시연 대본이 말하는 수치를 화면에서 확인한다. */
export async function showValidation(page: Page, meta: Meta): Promise<void> {
  const { validation } = meta;
  if (!validation) throw new Error("이 분석에는 검증 결과가 없습니다. --skip-validation 없이 다시 만드세요.");
  await page.getByRole("button", { name: "정보", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "정보", exact: true });
  const limits = panel.getByRole("button", { name: "한계점", exact: true });
  if ((await limits.getAttribute("aria-expanded")) !== "true") await limits.click();
  await expect(panel.getByRole("heading", { name: "얼마나 맞는지 확인한 방법" })).toBeVisible();
  await expect(panel).toContainText(validation.method);

  const main = tableRow(panel.getByRole("table", { name: /숨긴 유산이 들어온 비율/ }), "15%");
  const proximity = validation.comparisons.find((item) => item.key === "proximity_only");
  await expectCaptured(main.getByRole("cell").nth(0), captured(validation.captured, 15));
  await expectCaptured(main.getByRole("cell").nth(1), captured(proximity?.captured, 15));

  const distance = validation.by_distance.find((item) => item.buffer_m === 5000);
  const far = tableRow(panel.getByRole("table", { name: /알려진 유산이 가까이 없을 때/ }), "5km");
  const full = captured(distance?.full, 15);
  await expectCaptured(far.getByRole("cell").nth(0), full);
  // 무작위(15%)보다 낮으면 화면이 그렇게 적는다.
  if (full.site_percent !== null && full.site_percent < 15) await expect(far).toContainText("무작위보다 낮음");
  await expectCaptured(far.getByRole("cell").nth(1), captured(distance?.environment_only, 15));
}

/**
 * 덧붙임: 만든 두 구역을 "구역 비교" 표에 나란히 놓고, 두 열의 값이 두 구역의 마지막 분석 응답과 같은지 본다.
 * 화면 코드를 가져다 쓰지 않고 응답에서 여기서 만들어 맞춰 본다.
 */
import { expect, type Locator, type Page } from "@playwright/test";
import type { ClassShare, ZoneAnalysis } from "../src/lib/api";
import { areaRangeText, areaText, percentText, scoreText } from "./format";
import { awayText, zonePanel } from "./zone-result";
import { COMPARE_NAME, ZONE_NAME } from "./zone-steps";

/** "높음"의 등급 번호 */
const HIGH_LEVEL = 4;

/** '높음' 이상 등급의 비율을 더한 값. 등급 번호의 전제가 바뀌면 알 수 있게 이름도 본다. */
function highPercent(shares: readonly ClassShare[]): number {
  expect(shares.find((share) => share.level === HIGH_LEVEL)?.label).toBe("높음");
  return shares.filter((share) => share.level >= HIGH_LEVEL).reduce((sum, share) => sum + share.percent, 0);
}

function nearestText({ heritage }: ZoneAnalysis): string {
  if (!heritage.nearest) throw new Error("가장 가까운 지정유산이 없습니다.");
  return awayText(heritage.nearest.distance_m);
}

function overlapRangeText({ impact }: ZoneAnalysis): string {
  // 시연의 두 구역은 모두 "높음" 이상 구간이 있다(없으면 화면은 다른 문장을 적는다).
  expect(impact.high_risk_area_m2).toBeGreaterThan(0);
  const { min, max } = impact.excavation_in_high_risk_m2;
  return areaRangeText(min, max);
}

/** 견주는 줄: 표의 묶음, 항목 이름, 응답에서 만든 값 */
const ROWS: readonly (readonly [group: string, row: string, text: (analysis: ZoneAnalysis) => string])[] = [
  ["구역", "면적", (analysis) => areaText(analysis.zone.area_m2)],
  ["위험도", "‘높음’ 이상 비율", (analysis) => percentText(highPercent(analysis.inside.risk.classes))],
  ["위험도", "평균", (analysis) => scoreText(analysis.inside.risk.mean)],
  ["데이터 신뢰도", "평균", (analysis) => scoreText(analysis.inside.confidence.mean)],
  ["예측 불확실성", "평균", (analysis) => scoreText(analysis.inside.uncertainty.mean)],
  ["지정유산", "가장 가까운 유산까지 거리", nearestText],
  ["개발 영향", "겹쳐 굴착될 수 있는 범위", overlapRangeText],
];

/** 그 묶음의 그 항목 줄의 칸들. "평균"처럼 같은 항목 이름이 묶음마다 있다. */
const rowCells = (dialog: Locator, group: string, row: string): Locator =>
  dialog.locator(
    `xpath=.//tbody[tr/th[@scope="rowgroup"]/span[1][normalize-space(.)="${group}"]]` +
      `/tr[th[@scope="row" and normalize-space(.)="${row}"]]/td`,
  );

/** `mine`은 가상 구역의, `other`는 비교 구역의 마지막 분석 응답이다. */
export async function compareZones(page: Page, mine: ZoneAnalysis, other: ZoneAnalysis): Promise<void> {
  // 두 구역의 값이 같으면 열이 뒤바뀌거나 한 구역의 값을 두 번 적어도 통과한다.
  expect(areaText(mine.zone.area_m2)).not.toBe(areaText(other.zone.area_m2));

  const open = zonePanel(page).getByRole("button", { name: "구역 비교", exact: true });
  await open.click();
  const dialog = page.getByRole("dialog", { name: "구역 비교" });
  await expect(dialog.getByRole("table").locator("thead th")).toHaveText([ZONE_NAME, COMPARE_NAME]);
  for (const [group, row, text] of ROWS) {
    await expect(rowCells(dialog, group, row), `${group} ${row}`).toHaveText([text(mine), text(other)]);
  }
  await expect(
    dialog.getByText("숫자를 나란히 놓은 것이며 어느 구역이 개발에 더 알맞다는 뜻이 아닙니다.", { exact: false }),
  ).toBeVisible();

  await dialog.getByRole("button", { name: "닫기", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(zonePanel(page)).toBeVisible();
  await expect(open).toBeFocused();
}

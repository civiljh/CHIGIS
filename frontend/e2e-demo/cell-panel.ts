/**
 * "선택한 격자" 패널이 같은 격자의 `GET /api/v1/cells/at` 응답과 같은지 확인한다.
 * 응답에 있는 것이 화면에 있는지만 본다. 화면에 항목이 늘어도 깨지지 않게 전체 개수는 세지 않는다.
 */
import { expect, type Locator, type Page } from "@playwright/test";
import type { CellComponent, CellDetail, CellType, Factor, HeritageRef, Meta } from "../src/lib/api";
import {
  STATUS_TEXT,
  ZONE_TEXT,
  dateText,
  distanceText,
  factorValueText,
  measureText,
  percentText,
  rangeText,
  scoreText,
} from "./format";

export const cellPanel = (page: Page): Locator => page.getByRole("complementary", { name: "선택한 격자" });

const heritageText = (heritage: HeritageRef): string => `${heritage.name} (${heritage.designation})`;

/** 접는 항목을 원하는 상태로 만든다. 펼침은 다른 격자를 골라도 남으므로 지금 상태를 보고 누른다. */
export async function setOpen(button: Locator, open: boolean): Promise<void> {
  if ((await button.getAttribute("aria-expanded")) !== String(open)) await button.click();
  await expect(button).toHaveAttribute("aria-expanded", String(open));
}

/** 패널 위쪽의 요약: 세 지표, 자료 상태, 지정유산, 가장 높은 유형, 주의 */
export async function expectSummary(panel: Locator, cell: CellDetail): Promise<void> {
  const group = (name: string) => panel.getByRole("group", { name, exact: true });
  const environment = `${scoreText(cell.environment.score)} ${cell.environment.label}`;

  await expect(panel).toContainText(STATUS_TEXT[cell.analysis.data_status]);
  await expect(group("종합 위험도")).toContainText(`${scoreText(cell.risk.score)} ${cell.risk.label}`);
  await expect(group("종합 위험도")).toContainText(`환경 유사도만 보면 ${environment}`);
  // 알려진 유산에서 먼 격자에만 등급 옆에 '근거 부족'을 적는다.
  const far = cell.warnings.some((warning) => warning.code === "far_from_known_sites");
  await expect(group("종합 위험도").getByText("근거 부족", { exact: true })).toHaveCount(far ? 1 : 0);
  await expect(group("데이터 신뢰도")).toContainText(`${scoreText(cell.confidence.score)} ${cell.confidence.label}`);
  await expect(group("예측 불확실성")).toContainText(`${scoreText(cell.uncertainty.score)} ${cell.uncertainty.label}`);

  const { overlaps, nearest } = cell.heritage;
  if (overlaps.length > 0) {
    const notice = panel.getByRole("note").filter({ hasText: "지정·보호구역과 겹칩니다" });
    for (const item of overlaps) {
      await expect(notice).toContainText(`${heritageText(item)} · ${ZONE_TEXT[item.zone]}`);
    }
  } else if (nearest) {
    await expect(group("가장 가까운 유산")).toContainText(heritageText(nearest));
    await expect(group("가장 가까운 유산")).toContainText(`${ZONE_TEXT[nearest.zone]} · 거리 ${distanceText(nearest.distance_m)}`);
  }

  const dominant = cell.types.find((type) => type.key === cell.risk.dominant_type);
  if (!dominant) throw new Error(`응답의 types에 가장 높은 유형(${cell.risk.dominant_type})이 없습니다.`);
  await expect(group("가장 높은 유형")).toContainText(`${dominant.name} ${scoreText(dominant.score)} ${dominant.label}`);

  for (const warning of cell.warnings) {
    const notice = panel.getByRole("note").filter({ hasText: warning.message });
    await expect(notice).toContainText(`환경 유사도 ${environment}`);
  }
}

function typeRow(panel: Locator, type: CellType): Locator {
  return panel
    .getByRole("list", { name: "유산 유형별 점수" })
    .locator(":scope > li")
    .filter({ has: panel.page().locator(`#evidence-type-${type.key}`) });
}

export const typeButton = (panel: Locator, type: CellType): Locator =>
  typeRow(panel, type).getByRole("button", { name: `${type.name} 근거 보기`, exact: true });

async function expectFactor(content: Locator, factor: Factor): Promise<void> {
  const item = content.getByRole("listitem").filter({ has: content.page().getByText(factor.name, { exact: true }) });
  await expect(item).toContainText(`${factor.name} ${factorValueText(factor.value, factor.unit, factor.range_max)}`);
  const { site_percent: site, area_percent: area } = factor;
  const range = rangeText(factor.range_min, factor.range_max, factor.unit);
  if (site === null || area === null) {
    await expect(item).toContainText("비교할 자료가 없습니다.");
    return;
  }
  const where = range === null ? "같은 구간" : `같은 구간(${range})`;
  await expect(item).toContainText(`이 유형 유산의 ${percentText(site)}, 시 면적의 ${percentText(area)}가 ${where}에 있습니다.`);
}

async function expectComponent(content: Locator, component: CellComponent): Promise<void> {
  await expect(content).toContainText(`${component.name} ${scoreText(component.score)}`);
  switch (component.key) {
    case "environment":
      for (const factor of component.factors) await expectFactor(content, factor);
      break;
    case "proximity":
      await expect(content).toContainText(
        component.nearest_site_m === 0
          ? "이 격자가 같은 유형 유산의 구역과 겹칩니다."
          : `같은 유형에서 가장 가까운 유산까지 ${distanceText(component.nearest_site_m)}`,
      );
      break;
    case "rule":
      for (const grade of component.grades) {
        const item = content.locator("[data-rule-grades] > li").filter({ hasText: grade.name });
        await expect(item).toContainText(`${grade.name} ${measureText(grade.value, grade.unit)} 5단계 가운데 ${grade.grade}등급`);
      }
      await expect(content.getByRole("link", { name: component.source.title })).toHaveAttribute("href", component.source.url);
      break;
  }
}

/** 유형별 점수와 펼친 근거(요소 점수, 요인의 값과 비율, 거리, 입지 규칙 등급). 확인한 뒤 다시 접는다. */
export async function expectTypes(panel: Locator, cell: CellDetail): Promise<void> {
  for (const type of cell.types) {
    const row = typeRow(panel, type);
    await expect(row).toContainText(`${type.name} ${scoreText(type.score)}`);
    await expect(row.getByText(type.label, { exact: true }).first()).toBeVisible();

    const button = typeButton(panel, type);
    await setOpen(button, true);
    const content = panel.locator(`#evidence-type-${type.key}-content`);
    for (const component of type.components) await expectComponent(content, component);
    await setOpen(button, false);
  }
}

/** 접는 항목을 펼쳐 확인하고 다시 접는다. */
async function withSection(panel: Locator, title: RegExp, id: string, check: (content: Locator) => Promise<void>): Promise<void> {
  const button = panel.getByRole("button", { name: title });
  await setOpen(button, true);
  await check(panel.locator(`#evidence-${id}-content`));
  await setOpen(button, false);
}

export async function expectConfidence(panel: Locator, cell: CellDetail): Promise<void> {
  await withSection(panel, /^신뢰도에서 감점된 이유/, "confidence", async (content) => {
    for (const deduction of cell.confidence.deductions) {
      if (deduction.points > 0) {
        const row = content.getByRole("row").filter({ hasText: deduction.label });
        // 빼기 기호는 U+2212다.
        await expect(row).toContainText(`−${scoreText(deduction.points)}`);
      } else {
        await expect(content.getByRole("listitem").filter({ hasText: deduction.label })).toBeVisible();
      }
    }
    const total = content
      .getByRole("row")
      .filter({ has: content.page().getByRole("rowheader", { name: "데이터 신뢰도", exact: true }) });
    await expect(total).toContainText(scoreText(cell.confidence.score));
  });
}

const sourceOf = (meta: Meta, id: string) => meta.sources.find((source) => source.dataset_id === id);

export async function expectTerrain(panel: Locator, cell: CellDetail, meta: Meta): Promise<void> {
  await withSection(panel, /^지형 값/, "terrain", async (content) => {
    for (const item of cell.terrain) {
      const row = content.locator("dl > div").filter({ has: content.page().getByText(item.name, { exact: true }) });
      await expect(row.locator("dd").first()).toHaveText(measureText(item.value, item.unit));
      await expect(row).toContainText(`원본: ${sourceOf(meta, item.source_id)?.title ?? item.source_id}`);
    }
  });
}

export async function expectMissingInputs(panel: Locator, cell: CellDetail): Promise<void> {
  await withSection(panel, /^계산에 쓰지 못한 자료/, "missing", async (content) => {
    for (const item of cell.missing_inputs) await expect(content.getByText(item.name, { exact: true })).toBeVisible();
  });
}

export async function expectLimitsAndSources(panel: Locator, cell: CellDetail, meta: Meta): Promise<void> {
  await withSection(panel, /^한계와 출처/, "sources", async (content) => {
    for (const limitation of cell.limitations) {
      await expect(content.getByRole("listitem").filter({ hasText: limitation })).toBeVisible();
    }
    for (const id of cell.source_ids) {
      const source = sourceOf(meta, id);
      if (!source) throw new Error(`분석 정보의 sources에 ${id}가 없습니다.`);
      await expect(content.getByText(source.title, { exact: true })).toBeVisible();
      for (const line of source.attribution) await expect(content).toContainText(line);
      if (source.retrieved_at !== null) await expect(content).toContainText(`수집 ${dateText(source.retrieved_at)}`);
    }
    const row = (term: string) => content.locator("dl > div").filter({ has: content.page().getByText(term, { exact: true }) });
    await expect(row("분석 ID")).toContainText(cell.analysis.analysis_id);
    await expect(row("분석한 날짜")).toContainText(dateText(cell.analysis.created_at));
    await expect(row("모델 버전")).toContainText(cell.analysis.model_version);
  });
}

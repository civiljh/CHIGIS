/** "정보" → 한계점의 위성 임베딩 비교 묶음. 결과는 시험용 응답으로 대신한다(지어낸 수, data_status "simulated"). */
import { expect, test, type Locator, type Page } from "@playwright/test";
import type { Meta } from "../src/lib/api";
import { makeEmbeddingResult, type TestLanguage } from "../src/lib/embedding/testing";
import { makeMeta } from "../src/test-utils/api-fixtures";
import { FIXTURE_META, collectErrors, expectMapState, serveAnalysisFixtures, useFakeBasemap } from "./helpers";

const SWITCH = "EN KO 한국어 (Korean)";
/** 모델 비교가 있어야 새 묶음이 그 바로 다음인지 볼 수 있다. */
const META: Meta = { ...FIXTURE_META, model_comparison: makeMeta().model_comparison };
const SAME_ANALYSIS = META.analysis.analysis_id;

const at = (path: string) => (url: URL) => url.pathname === path;

/** 요청한 언어를 차례로 돌려주는 목록에 담는다. */
async function serve(page: Page, analysisId: string = SAME_ANALYSIS): Promise<TestLanguage[]> {
  const requested: TestLanguage[] = [];
  await serveAnalysisFixtures(page);
  await page.route(at("/api/v1/meta"), (route) => route.fulfill({ json: META }));
  await page.route(at("/api/v1/addresses"), (route) => route.fulfill({ json: { available: false, result: null } }));
  await page.route(at("/api/v1/features"), (route) =>
    route.fulfill({ json: { georef: "missing", graph: "missing", oldmap: "missing", embedding: "available" } }),
  );
  await page.route(at("/api/v1/embedding"), (route) => {
    const language: TestLanguage = route.request().headers()["accept-language"] === "en" ? "en" : "ko";
    requested.push(language);
    return route.fulfill({
      json: { available: true, result: makeEmbeddingResult({ analysis_id: analysisId }, language) },
    });
  });
  return requested;
}

/** "정보" → "한계점"을 편다. 좁은 화면에서는 패널이 닫혀 있다. */
async function openLimits(page: Page): Promise<Locator> {
  await page.goto("/");
  await expectMapState(page, "ready");
  await expect(page.getByTestId("data-status")).toBeVisible();
  const panel = page.locator("#panel-info");
  if (await panel.isHidden()) await page.getByRole("button", { name: "정보", exact: true }).click();
  const group = panel.getByRole("button", { name: "한계점", exact: true });
  await group.click();
  await expect(group).toHaveAttribute("aria-expanded", "true");
  return panel;
}

const toggle = (panel: Locator) => panel.locator("#embedding-comparison-title");
const content = (panel: Locator) => panel.locator("#embedding-comparison-content");
const row = (panel: Locator, table: string, method: string) =>
  panel.getByRole("table", { name: table }).getByRole("row", { name: method });

/** 문서와 패널 안에서 가로로 넘친 px */
async function overflow(page: Page, panel: Locator): Promise<number[]> {
  const documentOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  const scroller = await panel.locator(":scope > div.overflow-y-auto").evaluate((node) => node.scrollWidth - node.clientWidth);
  const section = await content(panel).evaluate((node) => {
    const right = node.getBoundingClientRect().right;
    return Math.max(0, ...[...node.querySelectorAll("*")].map((child) => child.getBoundingClientRect().right - right));
  });
  return [documentOverflow, scroller, Math.floor(section)];
}

test.beforeEach(async ({ page }) => {
  await useFakeBasemap(page);
});

test('한계점에서 모델 비교 다음에 접힌 묶음을 펴고, 라디오와 언어를 바꾼다', async ({ page }) => {
  const errors = collectErrors(page);
  const requested = await serve(page);
  const panel = await openLimits(page);

  const headings = await panel.locator("#info-limits-content h4").allInnerTexts();
  const model = headings.findIndex((text) => text.startsWith("기계학습 모델로 바꿔 본 결과"));
  expect(headings[model + 1]).toContain("사전학습 위성 모델로 바꿔 본 결과");

  await expect(toggle(panel)).toHaveAttribute("aria-expanded", "false");
  expect(requested).toEqual([]);

  await toggle(panel).click();
  await expect(toggle(panel)).toContainText("기준을 충족하지 않아 지수는 바꾸지 않았습니다.");
  expect(requested).toEqual(["ko"]);
  await expect(panel.getByRole("radio", { name: "전체 지수" })).toBeChecked();
  const methods = content(panel).locator("dl > div");
  await expect(content(panel).getByRole("heading", { name: "견준 방법" })).toBeVisible();
  await expect(methods).toHaveCount(3);
  await expect(methods.nth(1)).toHaveText("둘레 값시험용 둘레 값 설명입니다.");
  const top15 = "상위 15% 면적에 들어온 유산의 비율";
  const top65 = "상위 65% 면적에 들어온 유산의 비율";
  await expect(row(panel, top15, "둘레 값")).toContainText("52.2%");
  await expect(row(panel, top15, "둘레 값")).toContainText("+11.1%p");
  await expect(row(panel, top65, "둘레 값")).toContainText("차이가 있다고 말할 수 없음");
  await expect(content(panel)).toContainText("시험용 참고 까닭 문장입니다.");
  await expect(content(panel)).not.toContainText("지금 분석이 아닌");

  await panel.getByText("환경 요소만", { exact: true }).click();
  await expect(panel.getByRole("radio", { name: "환경 요소만" })).toBeChecked();
  await expect(row(panel, top15, "둘레 값")).toContainText("44.4%");
  await expect(row(panel, top65, "둘레 값")).toContainText("−1.1%p");

  await page.getByRole("switch", { name: SWITCH }).click();
  await expect(toggle(panel)).toContainText("What if we used a pretrained satellite model?");
  await expect(toggle(panel)).toContainText("It did not meet the preset rule, so the index is unchanged.");
  await expect(content(panel)).toContainText("Sample finding one.");
  await expect(methods.nth(1)).toHaveText("Ring valuesSample description of the ring values.");
  await expect(panel.getByRole("radio", { name: "Environment-only score" })).toBeChecked();
  await expect(toggle(panel)).toHaveAttribute("aria-expanded", "true");
  expect(requested).toEqual(["ko", "en"]);
  await expect(row(panel, "Share of heritage that fell in the top 15% of the area", "Ring values")).toContainText("+23.3 pp");
  // 영어 화면의 새 묶음에는 한글이 없다.
  expect(await content(panel).innerText()).not.toMatch(/[가-힣]/);

  await page.getByRole("switch", { name: SWITCH }).click();
  await expect(toggle(panel)).toContainText("사전학습 위성 모델로 바꿔 본 결과");
  await expect(content(panel)).toContainText("시험용 결과 문장 하나입니다.");

  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

for (const language of ["ko", "en"] as const) {
  test(`360px에서 넘치지 않고, 다른 분석의 결과면 알린다 (${language})`, async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 });
    await serve(page, "R0-another-analysis");
    const panel = await openLimits(page);
    if (language === "en") await page.getByRole("switch", { name: SWITCH }).click();

    await toggle(panel).click();
    await expect(panel.getByRole("table")).toHaveCount(2);
    await expect(content(panel)).toContainText(
      language === "ko"
        ? "지금 분석이 아닌 R0-another-analysis로 비교한 결과입니다."
        : "This comparison was made with a different analysis (R0-another-analysis).",
    );
    expect(await overflow(page, panel)).toEqual([0, 0, 0]);
  });
}

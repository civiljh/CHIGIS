/**
 * 패널 안의 화면 낭독기용 글자(sr-only)가 화면 전체를 늘리거나 밀지 않는다.
 * sr-only는 절대 위치라, 스크롤 영역이 기준이 아니면 바깥 상자를 늘려 프로그램의 스크롤(자동 스크롤,
 * 페이지 안 찾기, 화면 낭독기)이 화면 전체를 밀어 올린다. 분석 자료는 시험용(data_status "simulated")이다.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";
import type { Meta } from "../src/lib/api";
import { makeCell, makeMeta, makeZoneAnalysis } from "../src/test-utils/api-fixtures";
import { canvas, expectMapState, FIXTURE_META, serveAnalysisFixtures, useFakeBasemap } from "./helpers";

/** 검증 표와 자료 출처가 있어야 안내 패널이 길어지고 숨은 글자가 생긴다. */
const META: Meta = { ...FIXTURE_META, validation: makeMeta().validation, sources: makeMeta().sources };

test.beforeEach(async ({ page }) => {
  // 결과로 부드럽게 옮기는 동작이 시험의 스크롤과 겹치지 않게 한다.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await useFakeBasemap(page);
  await serveAnalysisFixtures(page);
  // 나중에 등록한 응답이 먼저 답한다.
  const answer = (path: string, json: unknown) =>
    page.route((url) => url.pathname === path, (route) => route.fulfill({ json }));
  await answer("/api/v1/meta", META);
  await answer("/api/v1/cells/at", makeCell({ analysis: FIXTURE_META.analysis }));
  await answer("/api/v1/zones/analyze", makeZoneAnalysis({ analysis: FIXTURE_META.analysis }));
});

const toolbar = (page: Page): Locator => page.getByRole("banner");

async function openZoneResults(page: Page): Promise<Locator> {
  await toolbar(page).getByRole("button", { name: "개발 구역", exact: true }).click();
  const panel = page.getByRole("complementary", { name: "개발 구역" });
  await panel.getByRole("button", { name: "좌표로 만들기" }).click();
  await panel.getByRole("button", { name: "지도 중심 좌표로 채우기" }).click();
  await panel.getByLabel("가로(동서, m)").fill("300");
  await panel.getByLabel("세로(남북, m)").fill("200");
  await panel.getByRole("button", { name: "사각형 만들기" }).click();
  await panel.getByLabel("개발 유형").selectOption("housing");
  await panel.getByRole("button", { name: /^분석/ }).click();
  await expect(panel.getByRole("region", { name: "분석 결과" })).toBeVisible();
  return panel;
}

async function openCellEvidence(page: Page): Promise<Locator> {
  const box = (await canvas(page).boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  const panel = page.getByRole("complementary", { name: "선택한 격자" });
  await expect(panel.getByRole("heading", { level: 3, name: "점수의 근거" })).toBeVisible();
  const closed = panel.locator('button[aria-expanded="false"]');
  while ((await closed.count()) > 0) await closed.first().click();
  return panel;
}

async function openInfo(page: Page): Promise<Locator> {
  const panel = page.getByRole("complementary", { name: "안내" });
  if (await panel.isHidden()) await toolbar(page).getByRole("button", { name: "안내" }).click();
  await expect(panel.getByRole("table")).toHaveCount(2);
  return panel;
}

/** 패널 맨 아래의 숨은 글자로 옮겨도 화면은 그대로이고, 패널 안에서만 스크롤한다. */
async function expectScreenStays(page: Page, panel: Locator): Promise<void> {
  const area = panel.locator(":scope > div.overflow-y-auto");
  await area.evaluate((element) => element.scrollTo(0, 0));
  const rendered = await panel.evaluate((element) => {
    // 접힌 항목 안의 글자는 상자가 없어 옮겨 갈 수 없다.
    const hidden = [...element.querySelectorAll(".sr-only")].filter((item) => item.getClientRects().length > 0);
    hidden.at(-1)?.scrollIntoView();
    return hidden.length;
  });
  expect(rendered).toBeGreaterThan(0);

  const root = toolbar(page).locator("..");
  const moved = await root.evaluate((element) => ({
    taller: element.scrollHeight - element.clientHeight,
    scrolled: element.scrollTop,
  }));
  expect(moved).toEqual({ taller: 0, scrolled: 0 });
  expect(await area.evaluate((element) => element.scrollTop)).toBeGreaterThan(0);
  await expect(toolbar(page)).toBeInViewport({ ratio: 1 });
}

const PANELS = [
  ["분석 결과가 있는 개발 구역 패널", openZoneResults],
  ["근거를 모두 펼친 격자 패널", openCellEvidence],
  ["안내 패널", openInfo],
] as const;

// 1024px 이상은 지도 옆에 붙고, 미만은 지도 위에 겹쳐 열린다.
for (const width of [1440, 800]) {
  test.describe(`${width}px`, () => {
    test.use({ viewport: { width, height: 900 } });

    for (const [name, open] of PANELS) {
      test(`${name}의 숨은 글자로 옮겨도 도구 막대가 그대로다`, async ({ page }) => {
        await page.goto("/");
        await expectMapState(page, "ready");
        await expectScreenStays(page, await open(page));
      });
    }
  });
}

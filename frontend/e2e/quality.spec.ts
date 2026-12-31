/**
 * 자료 품질과 이용 조건 화면 `/quality/`. 정보 패널의 링크로 같은 창에서 열거나 주소로 연다.
 * 자료 목록, 분석 정보, 배경지도는 시험용 자료(data_status "simulated", 지어낸 값)로 대신한다.
 */
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { makeDataset, makeQualityCheck, qualityOf } from "../src/test-utils/api-fixtures";
import { BASEMAP_HOST, FAKE_STYLE, collectErrors, serveAnalysisFixtures, type MetaMode } from "./helpers";

const LONG_URL = `https://example.test/license/${"a".repeat(120)}`;

/** 분석에 쓴 자료(`e2e_fixture`는 시험용 분석 정보의 출처)와 쓰지 않은 자료. 긴 글자로 넘침을 본다. */
const DATASETS = [
  makeDataset({
    dataset_id: "e2e_fixture",
    title: "시험용 국가유산 지정구역·보호구역 경계 자료 (이름이 긴 경우)",
    license: `시험용 이용 조건 원문입니다. ${LONG_URL}`,
    license_status: "unconfirmed",
    source_url: LONG_URL,
    valid_time: "1914–1915년 측도, 1936–1937년 2차 수정",
    record_count: 53_791_920,
    record_unit: "화소",
    processing: `시험용 처리 과정 설명입니다. ${LONG_URL}`,
    quality: qualityOf([
      makeQualityCheck(),
      makeQualityCheck({
        check_id: "area_consistency",
        status: "warn",
        message: "시험용 면적 속성이 계산값과 다른 항목이 54건 있습니다.",
        items: [...Array.from({ length: 50 }, (_, index) => `${"9".repeat(17)} (시험 ${index + 1}): 속성 1㎡`), "… 외 4건"],
      }),
    ]),
  }),
  makeDataset({
    dataset_id: "e2e_unused",
    title: "시험용 겹쳐 보기 지형도",
    record_unit: "장",
    notes: `시험용으로 겹쳐 보는 자료입니다. ${LONG_URL}`,
    in_analysis: false,
    purpose: "시험용으로 겹쳐 보는 데 쓴다는 설명입니다.",
    exclusion_reason: `시험용으로 쓰지 않은 까닭입니다. ${LONG_URL}`,
    fetched: false,
    retrieved_at: null,
    record_count: null,
    quality: null,
  }),
];

async function serve(context: BrowserContext, meta: MetaMode = "ready"): Promise<void> {
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: FAKE_STYLE }));
  // helpers의 함수는 Page를 받지만 route만 쓴다. 새 탭의 요청까지 가로채려면 context에 걸어야 한다.
  await serveAnalysisFixtures(context as unknown as Page, meta);
  await context.route(
    (url) => url.pathname === "/api/v1/datasets",
    (route) => route.fulfill({ json: { datasets: DATASETS } }),
  );
}

const toggle = (page: Page, title: string) =>
  page.getByRole("article", { name: title }).getByRole("button", { name: /자세한 내용/ });
const USED = DATASETS[0]!.title;
const UNUSED = DATASETS[1]!.title;
/** 접는 항목까지 편 카드의 항목 이름. `쓰지 않은 까닭`은 쓰지 않은 자료에만 있다. */
const TERMS = ["쓰임", "쓰지 않은 까닭", "덮는 범위", "좌표계", "처리할 때의 좌표계", "처리 과정", "기하 유형", "해상도", "위치 오차", "자료 상태", "이용 조건 원문", "출처 표기", "주의 사항", "출처 링크"];

/** 화면 옆으로 넘친 너비(px) */
const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("정보 패널의 링크가 같은 창에서 자료 품질 화면을 연다. 돌아갔다 다시 열면 맨 위다", async ({ page, context }) => {
  await serve(context);
  await page.goto("/");
  const panel = page.getByRole("complementary", { name: "정보", exact: true });
  if (await panel.isHidden()) await page.getByRole("button", { name: "정보", exact: true }).click();
  await panel.getByRole("button", { name: "자료 출처", exact: true }).click();
  const link = panel.getByRole("link", { name: "자료 품질과 이용 조건 자세히 보기" });

  const errors = collectErrors(page);
  await link.click();
  const quality = page;

  await expect(quality).toHaveURL(/\/quality\/$/);
  await expect(quality).toHaveTitle("자료 품질과 이용 조건 · CHIGIS");
  await expect(quality.getByRole("heading", { level: 1, name: "자료 품질과 이용 조건" })).toBeVisible();
  const table = quality.getByRole("table", { name: /제공 기관, 받은 날짜/ });
  await expect(table.locator('th[scope="rowgroup"]')).toHaveText([
    "분석에 쓴 자료",
    "분석에 쓰지 않은 자료위험도 계산에는 쓰지 않았습니다.",
  ]);
  await expect(quality.getByText("시험용 지질 자료가 없는 이유입니다.")).toBeVisible();
  expect(context.pages()).toHaveLength(1);

  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await page.goBack();
  await expect(panel).toBeVisible();
  await link.click();
  await expect(page).toHaveTitle("자료 품질과 이용 조건 · CHIGIS");
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

test("주소로 열고 새로 고쳐도 열리며 확인 필요 항목은 처음부터 펼쳐 있다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await page.goto("/quality/");

  await expect(toggle(page, USED)).toHaveAttribute("aria-expanded", "true");
  await expect(toggle(page, UNUSED)).toHaveAttribute("aria-expanded", "false");
  const used = page.getByRole("article", { name: USED });
  const unused = page.getByRole("article", { name: UNUSED });
  // 쓰지 않은 자료는 접은 채로도 쓰임과 까닭이 이름 아래에 보인다. 펴도 되풀이하지 않는다.
  await expect(used.getByRole("term")).toHaveText(TERMS.filter((term) => term !== "쓰지 않은 까닭"));
  await expect(unused.getByRole("term")).toHaveText(["쓰임", "쓰지 않은 까닭"]);
  await toggle(page, UNUSED).click();
  await expect(unused.getByRole("term")).toHaveText(TERMS);
  await toggle(page, UNUSED).click();
  await expect(used.getByText("확인 필요", { exact: true })).toBeVisible();
  await expect(used.getByText("시험용 면적 속성이 계산값과 다른 항목이 54건 있습니다.")).toBeVisible();
  await expect(used.getByText("일부만 보입니다. 이 밖에 4건이 더 있습니다.")).toBeVisible();
  await expect(used.getByText("(시험 11)", { exact: false })).toHaveCount(0);
  await used.getByRole("button", { name: "나머지 40개 보기" }).click();
  await expect(used.getByText("(시험 50)", { exact: false })).toBeVisible();
  await expect(used.getByText("시험용 통과 검사 문장입니다.")).toBeHidden();
  await used.getByRole("button", { name: "통과한 검사 1건" }).click();
  await expect(used.getByText("시험용 통과 검사 문장입니다.")).toBeVisible();
  await expect(page.getByRole("link", { name: "지도로 돌아가기" })).toHaveAttribute("href", "/");

  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "자료 품질과 이용 조건" })).toBeVisible();
  await expect(toggle(page, USED)).toHaveAttribute("aria-expanded", "true");
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
});

test("360px 화면에서는 표 대신 쌓아 보이고 모두 펴도 옆으로 넘치지 않는다", async ({ page, context }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await serve(context);
  await page.goto("/quality/");

  await expect(toggle(page, USED)).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(0);
  await expect(page.getByRole("term").filter({ hasText: "수량" }).first()).toBeVisible();
  await expect(page.getByRole("definition").filter({ hasText: "53,791,920화소" })).toBeVisible();
  await expect(page.getByRole("term").filter({ hasText: "처리할 때의 좌표계" }).first()).toBeVisible();
  await toggle(page, UNUSED).click();
  await page.getByRole("button", { name: "나머지 40개 보기" }).click();
  await page.getByRole("button", { name: "통과한 검사 1건" }).click();
  expect(await overflow(page)).toBe(0);
});

test("인쇄하면 접어 둔 내용도 펴고, 표 대신 쌓아 보인다", async ({ page, context }) => {
  await serve(context);
  await page.goto("/quality/");
  await expect(toggle(page, UNUSED)).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByRole("table")).toBeVisible();
  // 화면이 먼저 건 처리 뒤에 불린다. 그때 접힌 항목이 없어야 종이에 담기고, 표가 없어야 쪽을 나눈 뒤에
  // 모양이 바뀌지 않아 뒷부분이 잘리지 않는다.
  await page.evaluate(() => {
    window.addEventListener("beforeprint", () => {
      document.body.dataset["collapsed"] = String(document.querySelectorAll('[aria-expanded="false"]').length);
      document.body.dataset["tables"] = String(document.querySelectorAll("table").length);
    });
  });

  await page.pdf({ format: "A4" });

  await expect(page.locator("body")).toHaveAttribute("data-collapsed", "0");
  await expect(page.locator("body")).toHaveAttribute("data-tables", "0");
  await expect(page.getByRole("table")).toBeVisible();
  await expect(toggle(page, UNUSED)).toHaveAttribute("aria-expanded", "false");
});

test("분석 결과가 없어도 자료 목록은 보이고 넣지 못한 입력 자리에 안내한다", async ({ page, context }) => {
  await serve(context, "not_ready");
  await page.goto("/quality/");

  await expect(page.getByRole("table", { name: /제공 기관, 받은 날짜/ })).toBeVisible();
  await expect(page.locator('th[scope="rowgroup"]')).toHaveCount(0);
  const missing = page.getByRole("region", { name: "분석에 넣지 못한 입력" });
  await expect(missing.getByText("분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.")).toBeVisible();
});

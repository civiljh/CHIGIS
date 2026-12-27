/**
 * 유산의 관계 찾아보기 `/graph/`. 지도의 정보 패널에서 같은 창으로 열거나 주소로 연다.
 * 관계 자료, 기능 상태, 분석 정보, 배경지도는 시험용 자료(지어낸 값)로 대신한다.
 */
import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { writeAddress } from "../src/lib/graph/address";
import { NAME, SITE, makeGraphResult, makeHeritage } from "../src/lib/graph/testing";
import { BASEMAP_HOST, FAKE_STYLE, FIXTURE_META, collectErrors, serveAnalysisFixtures } from "./helpers";

const RESULT = makeGraphResult({ analysis_id: FIXTURE_META.analysis.analysis_id });

type GraphReply = "ready" | "not_made" | "not_ready";

async function serve(context: BrowserContext, reply: GraphReply = "ready", ready = RESULT): Promise<void> {
  await context.route(`https://${BASEMAP_HOST}/**`, (route) => route.fulfill({ json: FAKE_STYLE }));
  // helpers의 함수는 Page를 받지만 route만 쓴다. 새 탭의 요청까지 가로채려면 context에 걸어야 한다.
  await serveAnalysisFixtures(context as unknown as Page);
  await context.route(
    (url) => url.pathname === "/api/v1/features",
    (route) => route.fulfill({ json: { georef: "missing", graph: "available", oldmap: "missing", embedding: "missing" } }),
  );
  await context.route(
    (url) => url.pathname === "/api/v1/graph",
    (route) => {
      if (reply === "not_ready") {
        const error = { code: "data_not_ready", message: "시험용 안내: 관계 자료를 다시 만들어 주세요.", details: null };
        return route.fulfill({ status: 503, json: { error } });
      }
      const result = reply === "ready" ? ready : null;
      return route.fulfill({ json: { available: result !== null, result } });
    },
  );
}

const title = (page: Page, name: string) => page.getByRole("heading", { level: 2, name });
const neighbors = (page: Page) => page.getByRole("list", { name: /^겹치거나 500m 안의 유산/ });
const path = (page: Page) => page.getByRole("region", { name: "두 항목 사이의 길" });

/** 화면 옆으로 넘친 너비(px) */
const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

function expectNoErrors(errors: ReturnType<typeof collectErrors>): void {
  expect(errors.pageErrors).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
}

test("지도의 정보 패널에서 같은 창으로 열고, 찾아서 고른다", async ({ page, context }) => {
  await serve(context);
  await page.goto("/");
  const panel = page.getByRole("complementary", { name: "정보", exact: true });
  if (await panel.isHidden()) await page.getByRole("button", { name: "정보", exact: true }).click();
  const link = panel.getByRole("link", { name: "유산의 관계 찾아보기" });

  const errors = collectErrors(page);
  await link.click();
  const graph = page;

  await expect(graph).toHaveURL(/\/graph\/$/);
  await expect(graph).toHaveTitle("유산의 관계 찾아보기 · CHIGIS");
  await expect(graph.getByRole("heading", { level: 1, name: "유산의 관계 찾아보기" })).toBeVisible();
  await expect(graph.getByRole("region", { name: "자료의 규모" })).toContainText("22건");

  const finder = graph.getByRole("region", { name: "찾기" });
  await finder.getByRole("searchbox", { name: "이름" }).fill("가온왕");
  await finder.getByRole("link", { name: "인물 가온왕" }).click();
  await expect(title(graph, "인물 가온왕")).toBeFocused();
  await expect(graph).toHaveURL(new RegExp(`/graph/${writeAddress(NAME.king)}$`));
  await expect(graph.getByRole("list", { name: "이 이름이 나오는 유산 10곳" })).toBeVisible();
  await expect(graph.getByRole("region", { name: "읽는 법과 한계" })).toContainText(FIXTURE_META.analysis.analysis_id);
  expect(context.pages()).toHaveLength(1);

  // `#`만 바뀐 기록을 지나 지도로 갔다가 뒤로 가도, 주소와 보이는 화면이 어긋나지 않는다.
  await page.getByRole("link", { name: "지도로 돌아가기" }).click();
  await expect(panel).toBeVisible();
  await page.goBack();
  await expect(title(page, "인물 가온왕")).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("region", { name: "자료의 규모" })).toBeVisible();
  await expect(title(page, "인물 가온왕")).toHaveCount(0);
  await page.goBack();
  await expect(panel).toBeVisible();
  await expect(page).toHaveURL((url) => url.pathname === "/");
  expectNoErrors(errors);
});

test("주소로 열고, 그림의 줄을 눌러 옮긴 뒤 뒤로 돌아온다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await page.goto(`/graph/${writeAddress(SITE.pagoda)}`);

  await expect(title(page, "유산 시험용 가온사 삼층석탑")).toBeVisible();
  await expect(page.getByRole("img", { name: "이어진 유산 18곳의 위치" })).toBeVisible();
  // 넓은 화면에서는 선을 그린다.
  const lines = page.locator('svg[preserveAspectRatio="none"]');
  await expect(lines).toBeVisible();
  await expect(lines.locator("path")).toHaveCount(27);
  await page.getByRole("button", { name: "나머지 6개 더 보기" }).click();
  await expect(neighbors(page).getByRole("link")).toHaveCount(18);
  await expect(lines.locator("path")).toHaveCount(36);

  await neighbors(page).getByRole("link", { name: /시험용 나래 고분/ }).click();
  await expect(title(page, "유산 시험용 나래 고분")).toBeFocused();
  await expect(page.getByRole("region", { name: "근거 문장" })).toContainText("연표와 맞지 않음");

  await page.goBack();
  await expect(title(page, "유산 시험용 가온사 삼층석탑")).toBeVisible();
  await page.reload();
  await expect(title(page, "유산 시험용 가온사 삼층석탑")).toBeVisible();
  await expect(neighbors(page).getByRole("link")).toHaveCount(12);
  expectNoErrors(errors);
});

test("두 항목 사이의 길을 찾아 맞바꾸고 지운다", async ({ page, context }) => {
  await serve(context);
  const errors = collectErrors(page);
  await page.goto(`/graph/${writeAddress(NAME.king)}`);

  await page.getByRole("button", { name: "다른 항목까지의 길 찾기" }).click();
  const second = path(page).getByRole("searchbox", { name: "두 번째 항목" });
  await expect(second).toBeFocused();
  await second.fill("나래대사");
  await second.press("Enter");

  await expect(path(page)).toContainText("가온왕에서 나래대사까지 · 2단계");
  await expect(path(page).getByRole("listitem")).toHaveCount(2);
  await expect(page).toHaveURL(new RegExp(`${writeAddress(NAME.king, NAME.monk)}$`));
  await path(page).getByRole("button", { name: "두 항목 맞바꾸기" }).click();
  await expect(path(page)).toContainText("나래대사에서 가온왕까지 · 2단계");
  await expect(title(page, "인물 나래대사")).toBeVisible();
  await path(page).getByRole("button", { name: "길 지우기" }).click();
  await expect(path(page).getByRole("listitem")).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`${writeAddress(NAME.monk)}$`));
  expectNoErrors(errors);
});

test("아직 만들지 않았으면 만드는 방법을 알린다", async ({ page, context }) => {
  await serve(context, "not_made");
  const errors = collectErrors(page);
  await page.goto("/graph/");

  await expect(page.getByRole("note")).toContainText("관계 자료를 아직 만들지 않았습니다.");
  await expect(page.getByRole("note")).toContainText("python -m chigis.graph");
  expectNoErrors(errors);
});

test("결과를 쓸 수 없으면 서버의 문장을 보인다", async ({ page, context }) => {
  await serve(context, "not_ready");
  const errors = collectErrors(page);
  await page.goto("/graph/");

  await expect(page.getByRole("note")).toContainText("시험용 안내: 관계 자료를 다시 만들어 주세요.");
  await expect(page.getByRole("button", { name: "관계 자료 다시 시도" })).toBeVisible();
  expectNoErrors(errors);
});

for (const width of [360, 768]) {
  test(`${width}px 화면에서 옆으로 넘치지 않는다`, async ({ page, context }) => {
    await page.setViewportSize({ width, height: 800 });
    await serve(context);
    const errors = collectErrors(page);

    await page.goto("/graph/");
    await expect(page.getByRole("region", { name: "자료의 규모" })).toBeVisible();
    expect(await overflow(page)).toBe(0);

    for (const address of [SITE.pagoda, SITE.longName, NAME.king]) {
      await page.goto(`/graph/${writeAddress(address)}`);
      await expect(page.getByRole("img", { name: /^이어진 유산/ })).toBeVisible();
      // 좁은 화면에서는 찾기를 접는다.
      await expect(page.getByRole("searchbox", { name: "이름" })).toHaveCount(0);
      const more = page.getByRole("button", { name: /개 더 보기$/ });
      if (await more.count()) await more.click();
      expect(await overflow(page), `${width}px ${address}`).toBe(0);
    }

    // 768px 미만에서는 선을 그리지 않고 두 목록을 위아래로 쌓는다.
    await expect(page.locator('svg[preserveAspectRatio="none"]')).toBeVisible({ visible: width >= 768 });
    await page.goto(`/graph/${writeAddress(SITE.pagoda, SITE.longName)}`);
    await expect(path(page).getByRole("listitem").first()).toBeVisible();
    expect(await overflow(page)).toBe(0);
    await page.getByRole("button", { name: "찾기 펼치기" }).click();
    await expect(page.getByRole("searchbox", { name: "이름" })).toBeVisible();
    expect(await overflow(page)).toBe(0);
    expectNoErrors(errors);
  });
}

test("찾기 목록이 길어도 화면 아래에 빈 자리가 생기지 않는다", async ({ page, context }) => {
  // 목록에 50줄이 보이면 목록 안의 내용이 다른 부분보다 훨씬 길다.
  const many = Array.from({ length: 60 }, (_, index) => makeHeritage(100 + index));
  await serve(context, "ready", makeGraphResult({ analysis_id: RESULT.analysis_id, heritage: [...RESULT.heritage, ...many] }));
  await page.goto(`/graph/${writeAddress(SITE.rock)}`);
  await expect(page.getByRole("region", { name: "읽는 법과 한계" })).toBeVisible();
  await expect(page.getByRole("list", { name: "찾은 항목" }).getByRole("listitem")).toHaveCount(50);

  const blank = await page.evaluate(() => {
    const footer = document.querySelector("main")!.getBoundingClientRect().bottom + window.scrollY;
    return document.documentElement.scrollHeight - Math.max(footer, window.innerHeight);
  });
  expect(blank).toBeLessThanOrEqual(1);
});

test("그림 가운데 상자에 긴 이름이 잘리지 않고 다 보인다", async ({ page, context }) => {
  const long = makeHeritage(100, { name: "시험용 가람 아주 긴 이름의 하늘마루 동쪽 삼층탑" });
  await serve(context, "ready", makeGraphResult({ analysis_id: RESULT.analysis_id, heritage: [...RESULT.heritage, long] }));
  await page.setViewportSize({ width: 1024, height: 768 });
  await page.goto(`/graph/${writeAddress(long.code)}`);
  const box = page.locator(`p[title="${long.name}"]`);
  await expect(box).toBeVisible();

  const hidden = await box.evaluate((node) =>
    [node, ...node.querySelectorAll("span:last-child")].map((part) => part.scrollHeight - part.clientHeight),
  );
  expect(Math.max(...hidden)).toBeLessThanOrEqual(1);
});

/**
 * 시연 순서를 실제 서버와 실제 분석 결과로 끝까지 따라간다. 분석 응답은 바꾸지 않는다.
 * 실행: `npm run build` 뒤에 `npm run e2e:demo`
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import type { MapState } from "../e2e/helpers";
import type { Meta } from "../src/lib/api";
import { findByAddress } from "./address-steps";
import { compareZones } from "./compare-steps";
import { exploreRelations } from "./graph-steps";
import { overlayHistoryMap, watchHistoryTiles } from "./history-steps";
import { checkDemoReport } from "./report-steps";
import { getJson, inspectHighCell, inspectWeakCell, openCity, showValidation, switchMetrics } from "./steps";
import { analyzeDemoZone, checkDemoResult, compareWithHeritage, drawDemoZone, editAndReanalyze } from "./zone-steps";

/** 배경지도: "online"은 실제 배경지도 서버를 쓰고, "blocked"는 인터넷이 끊긴 것처럼 바깥 요청을 모두 막는다. */
type Basemap = "online" | "blocked";

/** 새 탭까지 모든 화면의 잡히지 않은 오류와 콘솔 오류. 우리 서버의 4xx·5xx도 콘솔 오류로 남으므로 거르지 않는다. */
function watchErrors(page: Page, basemap: Basemap, origin: string): string[] {
  const errors: string[] = [];
  page.context().on("weberror", (webError) => errors.push(`pageerror: ${webError.error().message}`));
  page.context().on("console", (message) => {
    if (message.type() !== "error") return;
    const { url } = message.location();
    // 일부러 막은 바깥 요청의 네트워크 오류만 뺀다.
    const blockedOnPurpose =
      basemap === "blocked" &&
      message.text().startsWith("Failed to load resource") &&
      url !== "" &&
      new URL(url).origin !== origin;
    if (!blockedOnPurpose) errors.push(`console: ${message.text()} ${url}`);
  });
  return errors;
}

/**
 * 위 도구 막대가 화면 안에 온전히 있고, 그 둘레의 요소(앱 루트, body, html)가 밀려 있지도 밀릴 수 있지도 않다.
 * 넘치는 내용이 있으면 `overflow: hidden`이어도 초점 이동 같은 프로그램의 스크롤이 화면을 밀 수 있는데,
 * 실제로 밀리는지는 조작의 순서와 시점에 따라 달라 `scrollTop`만으로는 놓친다.
 */
async function expectShellInPlace(page: Page): Promise<void> {
  const toolbar = page.getByRole("banner");
  await expect(toolbar).toBeInViewport({ ratio: 1 });
  const loose = await toolbar.evaluate((header) => {
    const found: string[] = [];
    for (let element = header.parentElement; element; element = element.parentElement) {
      const overflow = element.scrollHeight - element.clientHeight;
      if (element.scrollTop !== 0 || overflow > 1) {
        found.push(`${element.tagName.toLowerCase()} scrollTop ${element.scrollTop}, 넘침 ${overflow}px`);
      }
    }
    return found;
  });
  expect(loose).toEqual([]);
}

async function runDemo(page: Page, request: APIRequestContext, baseURL: string, basemap: Basemap): Promise<void> {
  const origin = new URL(baseURL).origin;
  const errors = watchErrors(page, basemap, origin);
  const historyTiles = watchHistoryTiles(page);
  if (basemap === "blocked") {
    // 보고서가 열리는 새 탭도 막는다.
    await page.context().route((url) => url.origin !== origin, (route) => route.abort("internetdisconnected"));
  }
  const mapState: MapState = basemap === "online" ? "ready" : "fallback";
  const meta = await getJson<Meta>(request, "/api/v1/meta");

  // 단계마다 도구 막대가 제자리에 있는지도 본다.
  const step = <T>(title: string, body: () => Promise<T>): Promise<T> =>
    test.step(title, async () => {
      const result = await body();
      await expectShellInPlace(page);
      return result;
    });
  const reportOptions = { origin, basemap, pdfPath: test.info().outputPath("report.pdf") };

  await step("1. 영어로 열린 지도를 한국어로 바꾸고 경주시 전체를 본다", () => openCity(page, meta, mapState));
  await step("1-1. 주소로 찾기", () => findByAddress(page, request));
  await step("2. 위험도, 데이터 신뢰도, 예측 불확실성을 나눠 본다", () => switchMetrics(page));
  await step("3-1. 첨성대 부근 격자의 점수와 근거", () => inspectHighCell(page, request, meta));
  await step("3-2. 감포 쪽 격자: 위험도는 낮지만 근거가 약한 곳", () => inspectWeakCell(page, request, meta));
  await step("3-3. 얼마나 맞는지 확인한 방법과 결과", () => showValidation(page, meta));
  await step("4. 과거 지도 겹쳐 보기", () => overlayHistoryMap(page, request, historyTiles));
  await step("5. 가상의 개발 구역을 지도에 그린다", () => drawDemoZone(page));
  const first = await step("6. 개발 조건을 넣고 분석한다", () => analyzeDemoZone(page));
  await step("7. 구역 안과 주변의 결과", () => checkDemoResult(page, first, meta));
  const second = await step("7-1. 모양을 고치면 이전 결과라고 알리고 다시 분석한다", () => editAndReanalyze(page, first, meta));
  await step("8. 보고서를 열어 확인하고 PDF로 저장한다", () => checkDemoReport(page, second, meta, reportOptions));
  if (basemap === "online") {
    const compared = await step("덧붙임(시간이 남으면): 지정유산과 겹치는 곳과 견준다", () => compareWithHeritage(page, first, meta));
    await step("덧붙임(시간이 남으면): 두 구역을 나란히 보기", () => compareZones(page, second.analysis, compared.analysis));
    await step("덧붙임(시간이 남으면): 유산의 관계", () => exploreRelations(page, request));
  }

  expect(errors).toEqual([]);
}

test.describe("시연 순서(실제 서버, 실제 분석 결과)", () => {
  test("실제 배경지도로 진행한다(인터넷 필요)", async ({ page, request, baseURL }) => {
    await runDemo(page, request, baseURL ?? "", "online");
  });

  test("배경지도 서버가 끊겨도 같은 순서로 진행한다", async ({ page, request, baseURL }) => {
    await runDemo(page, request, baseURL ?? "", "blocked");
  });
});

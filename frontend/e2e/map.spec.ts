import { expect, test } from "@playwright/test";
import {
  FAKE_BACKGROUND,
  FALLBACK_BACKGROUND,
  FAKE_STYLE,
  BASEMAP_HOST,
  blockExternalRequests,
  canvas,
  collectErrors,
  coordinateText,
  expectCanvasColor,
  expectMapState,
  mapContainer,
  scaleText,
  settledScale,
  useFakeBasemap,
  serveNoAnalysis,
} from "./helpers";

const NOTICE = "배경지도 서버에 연결할 수 없어 기본 배경으로 표시합니다. 분석 기능은 그대로 사용할 수 있습니다.";

test.describe("경주시 지도 화면", () => {
  // 배경지도 화면만 본다. 서버에 분석 결과가 있어도 격자가 배경을 덮지 않게 한다.
  test.beforeEach(async ({ page }) => {
    await serveNoAnalysis(page);
  });

  test("1. 지도가 ready가 되고 캔버스에 배경이 그려진다", async ({ page }) => {
    const errors = collectErrors(page);
    await useFakeBasemap(page);

    await page.goto("/");

    await expectMapState(page, "ready");
    await expect(canvas(page)).toBeVisible();
    await expectCanvasColor(page, FAKE_BACKGROUND);
    await expect(page.getByText(NOTICE)).toHaveCount(0);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("CHIGIS");
    await expect(page.getByRole("region", { name: "경주시 지도" })).toBeVisible();
    // 백엔드가 응답하면 서버 연결 안 됨이 아니어야 한다. 분석 데이터가 있는지는 저장소 상태에 따라 다르다.
    await expect(page.getByRole("contentinfo")).toContainText(/분석 데이터 (없음|준비됨)/);
    await expect(page.getByRole("contentinfo")).not.toContainText("서버 연결 안 됨");
    await expect(scaleText(page)).toBeVisible();
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("2. 외부 요청을 모두 막으면 fallback이 되고 안내가 보이며 확대가 동작한다", async ({ page, baseURL }) => {
    const errors = collectErrors(page);
    await blockExternalRequests(page, baseURL ?? "");

    await page.goto("/");

    await expectMapState(page, "fallback");
    await expect(page.getByText(NOTICE)).toBeVisible();
    await expect(page.getByRole("button", { name: "다시 시도" })).toBeEnabled();
    await expectCanvasColor(page, FALLBACK_BACKGROUND);

    // 확대·축소는 애니메이션이므로 끝난 뒤의 축척을 비교한다. 분모가 작을수록 더 확대된 것이다.
    const initial = await settledScale(page);
    await page.getByRole("button", { name: "확대" }).click();
    await expect.poll(() => settledScale(page)).toBeLessThan(initial * 0.6);
    const zoomedIn = await settledScale(page);

    await page.getByRole("button", { name: "축소" }).click();
    await expect.poll(() => settledScale(page)).toBeGreaterThan(zoomedIn * 1.5);
    expect(errors.pageErrors).toEqual([]);
    expect(errors.consoleErrors).toEqual([]);
  });

  test("3. 다시 시도를 누르면 복구된다", async ({ page, baseURL }) => {
    await blockExternalRequests(page, baseURL ?? "");
    await page.goto("/");
    await expectMapState(page, "fallback");
    await expect(page.getByText(NOTICE)).toBeVisible();

    // 연결이 돌아온 상황: 막기를 풀고 가짜 배경지도를 둔다.
    await page.unrouteAll({ behavior: "wait" });
    await useFakeBasemap(page);
    await page.getByRole("button", { name: "다시 시도" }).click();

    await expectMapState(page, "ready");
    await expect(page.getByText(NOTICE)).toHaveCount(0);
    await expectCanvasColor(page, FAKE_BACKGROUND);
  });

  test("3-2. 다시 시도했는데도 연결되지 않으면 그렇다고 알리고 안내를 유지한다", async ({ page, baseURL }) => {
    await blockExternalRequests(page, baseURL ?? "");
    await page.goto("/");
    await expectMapState(page, "fallback");

    await page.getByRole("button", { name: "다시 시도" }).click();

    await expect(page.getByText("다시 시도했지만 아직 연결되지 않았습니다.")).toBeVisible();
    await expectMapState(page, "fallback");
    await expect(page.getByRole("button", { name: "다시 시도" })).toBeEnabled();
  });

  test("4. 마우스를 움직이면 좌표가 바뀌고, 지도 밖으로 나가면 중심 좌표로 돌아간다", async ({ page }) => {
    await useFakeBasemap(page);
    await page.goto("/");
    await expectMapState(page, "ready");
    const box = await canvas(page).boundingBox();
    if (!box) throw new Error("지도 캔버스가 보이지 않습니다.");
    await expect(coordinateText(page)).toContainText("중심");
    const center = await coordinateText(page).innerText();
    expect(center).toMatch(/^중심\s+경도 \d+\.\d{5}\s+위도 \d+\.\d{5}$/);

    await page.mouse.move(box.x + box.width * 0.3, box.y + box.height * 0.5);
    await expect(coordinateText(page)).toContainText("커서");
    const first = await coordinateText(page).innerText();
    expect(first).toMatch(/경도 12\d\.\d{5}\s+위도 3\d\.\d{5}/);

    await page.mouse.move(box.x + box.width * 0.7, box.y + box.height * 0.5);
    await expect(coordinateText(page)).not.toHaveText(first, { useInnerText: true });
    await expect(coordinateText(page)).toContainText("커서");

    await page.mouse.move(box.x + box.width * 0.5, 22); // 도구 막대 위
    await expect(coordinateText(page)).toContainText("중심");
    await expect(coordinateText(page)).toHaveText(center, { useInnerText: true });
  });

  test("5. 키보드만으로 정보 패널을 열고 Esc로 닫는다", async ({ page }) => {
    await useFakeBasemap(page);
    await page.goto("/");
    await expectMapState(page, "ready");
    const infoButton = page.getByRole("button", { name: "정보", exact: true });
    const infoPanel = page.getByRole("complementary", { name: "정보", exact: true });
    await expect(infoButton).toHaveAttribute("aria-expanded", "false");
    await expect(infoPanel).toBeHidden();

    await page.keyboard.press("Tab"); // 다른 화면
    await page.keyboard.press("Tab"); // 레이어
    await page.keyboard.press("Tab"); // 개발 구역
    await page.keyboard.press("Tab"); // 전체 보기
    await page.keyboard.press("Tab"); // 정보
    await expect(infoButton).toBeFocused();
    await page.keyboard.press("Enter");

    await expect(infoPanel).toBeVisible();
    await expect(infoButton).toHaveAttribute("aria-expanded", "true");
    await expect(infoPanel.getByRole("heading", { level: 2, name: "정보" })).toBeFocused();
    await expect(infoPanel).toContainText("유적이 있는 위치를 확정하지 않습니다.");
    await expect(infoPanel).toContainText("위험도");
    await expect(infoPanel).toContainText("데이터 신뢰도");
    await expect(infoPanel).toContainText("예측 불확실성");
    await expect(infoPanel).toContainText("OpenFreeMap");

    // 접힌 묶음도 자판으로 펴고 접는다.
    const cautions = infoPanel.getByRole("button", { name: "유의사항", exact: true });
    await cautions.focus();
    await page.keyboard.press("Enter");
    await expect(cautions).toHaveAttribute("aria-expanded", "true");
    await expect(infoPanel.getByText("유적이 있는 위치를 확정하지 않습니다.")).toBeVisible();
    await page.keyboard.press("Space");
    await expect(cautions).toHaveAttribute("aria-expanded", "false");

    await page.keyboard.press("Escape");

    await expect(infoPanel).toBeHidden();
    await expect(infoButton).toHaveAttribute("aria-expanded", "false");
    await expect(infoButton).toBeFocused();
  });

  test("6. 390×844에서는 가로 스크롤이 없고 패널이 지도 위로 겹쳐 열린다", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await useFakeBasemap(page);
    await page.goto("/");
    await expectMapState(page, "ready");

    const overflow = () =>
      page.evaluate(() => ({
        document: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        body: document.body.scrollWidth - document.body.clientWidth,
      }));
    expect(await overflow()).toEqual({ document: 0, body: 0 });

    // 좁은 화면에서는 패널이 닫혀 있고, 상태 표시줄에는 좌표와 상태만 남는다.
    await expect(page.getByRole("complementary", { name: "레이어" })).toBeHidden();
    await expect(page.getByRole("button", { name: "레이어" })).toHaveAttribute("aria-expanded", "false");
    const statusBar = page.getByRole("contentinfo");
    await expect(statusBar).toContainText("경도");
    await expect(statusBar).toContainText(/분석 데이터 (없음|준비됨)/);
    await expect(scaleText(page)).toBeHidden();
    await expect(page.getByText("표시 EPSG:3857 · 분석 EPSG:5179")).toBeHidden();

    const mapBefore = await mapContainer(page).boundingBox();
    await page.getByRole("button", { name: "정보", exact: true }).click();
    const panel = page.getByRole("complementary", { name: "정보", exact: true });
    await expect(panel).toBeVisible();
    const mapAfter = await mapContainer(page).boundingBox();
    const panelBox = await panel.boundingBox();

    // 겹쳐 열렸으므로 지도 칸의 크기는 그대로이고, 패널이 지도 칸 안에 들어온다.
    expect(mapAfter?.width).toBe(mapBefore?.width);
    expect(panelBox).not.toBeNull();
    if (panelBox && mapAfter) {
      expect(panelBox.x).toBeGreaterThanOrEqual(mapAfter.x);
      expect(panelBox.x + panelBox.width).toBeLessThanOrEqual(mapAfter.x + mapAfter.width + 1);
      expect(panelBox.y).toBeLessThanOrEqual(mapAfter.y + 1);
    }
    expect(await overflow()).toEqual({ document: 0, body: 0 });

    // 레이어를 열면 정보는 닫히고, Esc로 닫으면 초점이 버튼으로 돌아온다.
    await page.getByRole("button", { name: "레이어" }).click();
    await expect(page.getByRole("complementary", { name: "레이어" })).toBeVisible();
    await expect(panel).toBeHidden();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("complementary", { name: "레이어" })).toBeHidden();
    await expect(page.getByRole("button", { name: "레이어" })).toBeFocused();
  });

  test("7. 배경지도는 받았지만 타일 요청이 계속 실패하면 같은 안내를 보인다", async ({ page }) => {
    const errors = collectErrors(page);
    await page.route(`https://${BASEMAP_HOST}/**`, (route) =>
      route.fulfill({
        json: {
          ...FAKE_STYLE,
          sources: { fake: { type: "vector", tiles: ["https://tiles.fake.test/{z}/{x}/{y}.pbf"], maxzoom: 14 } },
          layers: [
            ...FAKE_STYLE.layers,
            { id: "fake-lines", type: "line", source: "fake", "source-layer": "fake" },
          ],
        },
      }),
    );
    await page.route("https://tiles.fake.test/**", (route) => route.abort("connectionrefused"));

    await page.goto("/");

    await expectMapState(page, "fallback");
    await expect(page.getByText(NOTICE)).toBeVisible();
    await expectCanvasColor(page, FALLBACK_BACKGROUND);
    expect(errors.pageErrors).toEqual([]);
  });

  test("8. 배경 없음을 고르면 단색 배경이 되고 안내는 나오지 않는다", async ({ page }) => {
    await useFakeBasemap(page);
    await page.goto("/");
    await expectMapState(page, "ready");

    await page.getByRole("radio", { name: /배경 없음/ }).check();

    await expectMapState(page, "ready");
    await expectCanvasColor(page, FALLBACK_BACKGROUND);
    await expect(page.getByText(NOTICE)).toHaveCount(0);

    await page.getByRole("radio", { name: /일반 지도/ }).check();
    await expectMapState(page, "ready");
    await expectCanvasColor(page, FAKE_BACKGROUND);
  });

  test("9. 넓은 화면에서는 패널을 열면 지도 칸이 줄고 지도가 따라 바뀐다", async ({ page }) => {
    await useFakeBasemap(page);
    await page.goto("/");
    await expectMapState(page, "ready");
    const before = await mapContainer(page).boundingBox();
    const canvasBefore = await canvas(page).boundingBox();

    await page.getByRole("button", { name: "정보", exact: true }).click();
    await expect(page.getByRole("complementary", { name: "정보", exact: true })).toBeVisible();

    await expect
      .poll(async () => (await mapContainer(page).boundingBox())?.width)
      .toBe((before?.width ?? 0) - 360);
    await expect
      .poll(async () => (await canvas(page).boundingBox())?.width)
      .toBe((canvasBefore?.width ?? 0) - 360);
    await expectCanvasColor(page, FAKE_BACKGROUND);
  });

  test("10. 360px에서 서버 연결이 끊겨도 상태 표시줄의 좌표가 잘리지 않는다", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await serveNoAnalysis(page);
    await page.route(
      (url) => url.pathname === "/api/v1/health",
      (route) => route.abort("connectionrefused"),
    );
    await useFakeBasemap(page);
    await page.goto("/");
    await expectMapState(page, "ready");
    await expect(page.getByRole("button", { name: "다시 확인" })).toBeVisible();

    const clipped = await page.getByRole("contentinfo").evaluate((footer) =>
      [footer, ...footer.querySelectorAll<HTMLElement>("*")]
        .filter((el) => el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1)
        .map((el) => `${el.textContent} ${el.scrollWidth}/${el.clientWidth}`),
    );
    expect(clipped).toEqual([]);
  });

  for (const width of [360, 1280]) {
    test(`11. ${width}px에서 "다시 확인" 버튼과 초점 테두리가 상태 표시줄에 잘리지 않는다`, async ({ page }) => {
      await page.setViewportSize({ width, height: 740 });
      await serveNoAnalysis(page);
      await page.route(
        (url) => url.pathname === "/api/v1/health",
        (route) => route.abort("connectionrefused"),
      );
      await useFakeBasemap(page);
      await page.goto("/");
      await expectMapState(page, "ready");
      const button = page.getByRole("button", { name: "다시 확인" });
      await expect(button).toBeVisible();
      // 키보드로 초점을 옮겨야 초점 테두리가 보인다.
      await button.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      await expect(button).toBeFocused();

      const fit = await button.evaluate((element) => {
        const footer = element.closest("footer")!;
        const bar = footer.getBoundingClientRect();
        const box = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        // 테두리가 버튼 바깥으로 나가는 폭. 안쪽에 그리면 0이다.
        const ring = Math.max(0, parseFloat(style.outlineOffset) + parseFloat(style.outlineWidth));
        return {
          focusVisible: element.matches(":focus-visible"),
          outline: style.outlineStyle,
          height: box.height,
          above: box.top - ring - (bar.top + parseFloat(getComputedStyle(footer).borderTopWidth)),
          below: bar.bottom - (box.bottom + ring),
        };
      });
      expect(fit.focusVisible).toBe(true);
      expect(fit.outline).toBe("solid");
      expect(fit.height).toBeGreaterThanOrEqual(24);
      expect(fit.above).toBeGreaterThanOrEqual(0);
      expect(fit.below).toBeGreaterThanOrEqual(0);
    });
  }

  for (const [language, text] of [
    ["ko", "서버가 켜지는 중일 수 있음(1분쯤)"],
    ["en", "Server may be starting (about 1 min)"],
  ] as const) {
    test(`12. 360px에서 서버가 5초 넘게 답하지 않으면 켜지는 중일 수 있다고 알리고 좌표를 가리지 않는다(${language})`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: 360, height: 740 });
      await page.addInitScript((value) => window.localStorage.setItem("chigis.language.v1", value), language);
      await serveNoAnalysis(page);
      // 답하지도 거절하지도 않는다. 쉬던 서버가 켜지는 동안과 같다.
      await page.route(
        (url) => url.pathname === "/api/v1/health",
        () => undefined,
      );
      await useFakeBasemap(page);
      await page.goto("/");
      await expectMapState(page, "ready");

      const footer = page.getByRole("contentinfo");
      const server = footer.getByRole("status");
      await expect(server).toContainText(text, { timeout: 15_000 });
      await expect(footer.getByRole("button")).toHaveCount(0);

      // 잘리지 않고 좌표와 겹치지 않는다. 글꼴 상자가 줄 높이보다 커서 scrollHeight는 늘 크게 나오므로 세로는 상자 위치로 본다.
      const clipped = await footer.evaluate((element) =>
        [element, ...element.querySelectorAll<HTMLElement>("*")]
          .filter((el) => el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1)
          .map((el) => `${el.textContent} ${el.scrollWidth}/${el.clientWidth}`),
      );
      expect(clipped).toEqual([]);
      const bar = (await footer.boundingBox())!;
      const coordinates = (await footer.locator(":scope > div").first().boundingBox())!;
      const readout = (await server.boundingBox())!;
      expect(coordinates.x + coordinates.width).toBeLessThanOrEqual(readout.x + 0.5);
      // 바깥 두 상자는 글자가 넘쳐도 막대 높이 그대로라 글자 span도 본다(좌표 셋, 서버 상태 하나).
      const spans = [
        ...(await footer.locator(":scope > div").first().locator("span").all()),
        ...(await server.locator("span").all()),
      ];
      expect(spans).toHaveLength(4);
      const spanBoxes = await Promise.all(spans.map(async (span) => (await span.boundingBox())!));
      // span 상자 높이는 줄 수×13px이라 글꼴이 줄 밖으로 나가는 몫은 들어 있지 않다. 0.5px은 반올림 몫이다.
      for (const box of [coordinates, readout, ...spanBoxes]) {
        expect(box.y).toBeGreaterThanOrEqual(bar.y);
        expect(box.y + box.height).toBeLessThanOrEqual(bar.y + bar.height + 0.5);
      }
    });
  }
});

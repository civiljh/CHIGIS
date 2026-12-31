/**
 * 지도 화면의 두 언어. 저장해 둔 것이 없는 브라우저(첫 방문)로 시작한다.
 * 분석·과거 지도·주소의 응답은 시험용 자료를 page.route로 준다. 실제 분석이나 주소가 아니다.
 * 가짜 서버는 요청의 Accept-Language를 보고 답한다: "en"이면 서버의 글을 영어 자리 문장으로 바꾼다.
 * 그래서 머리글을 빠뜨리거나 언어를 바꾸고 다시 받지 않으면 영어 화면에 한글이 남아 시험이 실패한다.
 */
import { expect, test, type Locator, type Page, type Route } from "@playwright/test";
import { makeMatch, makeResponse } from "../src/lib/address/testing";
import type { AddressSearchResponse } from "../src/lib/api/addresses";
import { makeHistoryMap } from "../src/lib/histmap/testing";
import { makeAddressSummary } from "../src/lib/info/testing";
import { messagesKo } from "../src/lib/messages.ko";
import { makeCell } from "../src/test-utils/api-fixtures";
import {
  BASEMAP_HOST,
  FIXTURE_META,
  blockExternalRequests,
  canvas,
  centerOf,
  collectErrors,
  expectMapState,
  fixtureCell,
  mapContainer,
  scaleText,
  serveAnalysisFixtures,
  settledScale,
  useFakeBasemap as fakeBasemap,
} from "./helpers";

test.use({ storageState: { cookies: [], origins: [] } });

const SAMPLE = centerOf(fixtureCell(4, 2));
const HERITAGE_CODE = "00000000000000001";
/** 유산의 영어 이름. 영어 응답의 이름과 지도 이름표(`/heritage-names`)에 같이 쓴다. */
const ENGLISH_NAMES: Record<string, string> = { [HERITAGE_CODE]: "Test heritage 1" };
const HANGUL = /[가-힣ㄱ-ㅎㅏ-ㅣ]/;

// ── 시험용 서버 ─────────────────────────────────────────────────────

/** 서버가 영어일 때에도 원문 그대로 두는 것(docs/API.md 12장) */
const KEPT = new Set(["name_ko", "road_address", "lot_address", "building_name", "matched_lot", "area_name", "query", "roads"]);

/** 서버가 영어로 주는 이름 가운데 화면의 좁은 자리에 들어가는 것. 실제 길이로 보려고 그대로 쓴다. */
const SERVER_WORDS: Record<string, string> = {
  "매우 낮음": "Very low",
  낮음: "Low",
  보통: "Moderate",
  높음: "High",
  "매우 높음": "Very high",
  "종합 위험도": "Overall risk",
  "데이터 신뢰도": "Data confidence",
  "예측 불확실성": "Prediction uncertainty",
  "고분·묘": "Tombs",
  불교유산: "Buddhist heritage",
  "성곽·관아": "Fortresses and government offices",
  "생활·생산·기타": "Settlement, production and other",
};

/** 응답의 한글 글을 영어 자리 문장으로 바꾼다. 코드와 이름이 있는 것(유산)에는 원래 이름을 `name_ko`로 더한다. */
function englishTranslator(): (value: unknown) => unknown {
  const seen = new Map<string, string>();
  const translate = (value: unknown, key = ""): unknown => {
    if (typeof value === "string") {
      if (KEPT.has(key) || !HANGUL.test(value)) return value;
      if (!seen.has(value)) seen.set(value, SERVER_WORDS[value] ?? `English server text ${seen.size + 1}`);
      return seen.get(value);
    }
    if (Array.isArray(value)) return value.map((item) => translate(item, key));
    if (value === null || typeof value !== "object") return value;
    const result: Record<string, unknown> = {};
    for (const [name, item] of Object.entries(value)) result[name] = translate(item, name);
    const { code, name: original } = value as { code?: unknown; name?: unknown };
    if (typeof code === "string" && typeof original === "string" && HANGUL.test(original)) {
      result["name"] = ENGLISH_NAMES[code] ?? result["name"];
      result["name_ko"] = original;
    }
    return result;
  };
  return (value) => translate(value);
}

const HERITAGE = {
  code: HERITAGE_CODE,
  name: "시험용 유산 1",
  designation: "사적",
  zone: "designated",
  type: "tomb",
  era: null,
} as const;

const CELL = makeCell({ heritage: { overlaps: [HERITAGE], nearest: { ...HERITAGE, distance_m: 0 } } });

function addressAnswer(query: string): AddressSearchResponse {
  if (query === "시험로 30") {
    const matches = [makeMatch("shops"), makeMatch("road_shape", { id: "e2e-b", road_address: "시험로 30" })];
    return makeResponse({ outcome: "near", total: 2, matches });
  }
  return makeResponse({ outcome: "none", query: null, total: 0, matches: [] });
}

interface Server {
  /** 받은 API 요청의 경로와 언어 */
  requests: { path: string; language: string }[];
  set: (mode: { meta?: "ready" | "not_ready"; health?: "ok" | "offline"; cell?: "ready" | "outside" }) => void;
}

async function serve(page: Page): Promise<Server> {
  const translate = englishTranslator();
  const state = { meta: "ready", health: "ok", cell: "ready" };
  const requests: Server["requests"] = [];
  // 지도 파일은 분석 시험 자료를 쓴다. 뒤에 등록한 길이 앞서므로 API는 아래에서 답한다.
  await serveAnalysisFixtures(page);
  await page.route(
    (url) => url.pathname === "/tiles/history.pmtiles",
    (route) => route.fulfill({ status: 500 }),
  );
  await page.route(
    (url) => url.pathname.startsWith("/api/v1/"),
    async (route: Route) => {
      const url = new URL(route.request().url());
      const language = route.request().headers()["accept-language"] ?? "";
      requests.push({ path: url.pathname, language });
      const send = (body: unknown, status = 200) =>
        route.fulfill({ status, json: language === "en" ? translate(body) : body });
      const fail = (status: number, code: string, message: string) =>
        send({ error: { code, message, details: null } }, status);
      switch (url.pathname) {
        case "/api/v1/health":
          return state.health === "offline"
            ? route.abort("connectionrefused")
            : send({ status: "ok", app: "chigis", version: "0.1.0", data_ready: true });
        case "/api/v1/meta":
          return state.meta === "not_ready"
            ? fail(503, "data_not_ready", "분석 결과가 아직 없습니다. 분석을 먼저 실행해 주세요.")
            : send(FIXTURE_META);
        case "/api/v1/cells/at":
          return state.cell === "outside"
            ? fail(404, "outside_study_area", "경주시 경계 밖의 위치입니다.")
            : send(CELL);
        case "/api/v1/history-map":
          return send({ available: true, map: makeHistoryMap() });
        case "/api/v1/addresses":
          return send({ available: true, result: makeAddressSummary() });
        case "/api/v1/addresses/search":
          return send(addressAnswer(url.searchParams.get("q") ?? ""));
        case "/api/v1/heritage-names":
          return send({ names: ENGLISH_NAMES, note: "Unofficial English titles." });
        default:
          return route.fulfill({ status: 404, json: { detail: "Not Found" } });
      }
    },
  );
  return { requests, set: (mode) => Object.assign(state, mode) };
}

async function open(page: Page, baseURL: string): Promise<Server> {
  await blockExternalRequests(page, baseURL);
  const server = await serve(page);
  await fakeBasemap(page);
  await page.goto("/");
  await expectMapState(page, "ready");
  return server;
}

// ── 화면 확인 ───────────────────────────────────────────────────────

/** `lang="ko"` 밖에 남은 한글. 글자, 접근 이름과 설명 속성, 문서 제목을 본다. */
async function strayHangul(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const hangul = /[가-힣ㄱ-ㅎㅏ-ㅣ]/;
    const excluded = (element: Element | null): boolean =>
      element === null || element.closest('[lang="ko"], script, style, noscript, template') !== null;
    const found: string[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent ?? "";
      if (hangul.test(text) && !excluded(node.parentElement)) found.push(text.trim());
    }
    for (const element of document.body.querySelectorAll("*")) {
      for (const name of ["aria-label", "aria-description", "aria-valuetext", "title", "placeholder", "alt"]) {
        const value = element.getAttribute(name) ?? "";
        if (hangul.test(value) && !excluded(element)) found.push(`${name}: ${value}`);
      }
    }
    if (hangul.test(document.title)) found.push(`document.title: ${document.title}`);
    return found;
  });
}

/** 보이는 글자가 있는 버튼·링크·스위치의 접근 이름은 그 글자를 품는다(WCAG 2.5.3). */
async function mislabelled(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const flat = (text: string) => text.replace(/\s+/g, " ").trim().toLowerCase();
    const visibleText = (element: Element): string => {
      // 언어 스위치의 "EN KO"는 읽지 않게 감췄지만(aria-hidden) 눈에는 보이는 글자다.
      const unseen = element.getAttribute("role") === "switch" ? ".sr-only" : '.sr-only, [aria-hidden="true"]';
      const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
      let text = "";
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (!node.parentElement?.closest(unseen)) text += ` ${node.textContent ?? ""}`;
      }
      return flat(text);
    };
    return [...document.querySelectorAll('button[aria-label], a[aria-label], summary[aria-label], [role="button"][aria-label]')]
      .map((element) => ({ label: flat(element.getAttribute("aria-label")!), text: visibleText(element) }))
      .filter(({ label, text }) => text !== "" && !label.includes(text))
      .map(({ label, text }) => `${text} → ${label}`);
  });
}

async function expectEnglishOnly(page: Page, step: string): Promise<void> {
  await expect.poll(() => strayHangul(page), { message: `${step}: 영어 화면에 남은 한글` }).toEqual([]);
  expect(await mislabelled(page), `${step}: 접근 이름`).toEqual([]);
}

/** 가로로 넘치거나 잘린 것, 눌린 막대와 잘린 선택 칸. 가로로 밀어 보는 칸 안과 지도 그림판은 뺀다. */
async function spilled(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const limit = document.documentElement.clientWidth + 1;
    const found: string[] = [];
    if (document.documentElement.scrollWidth > limit) found.push("문서가 가로로 넘침");
    if (document.body.scrollWidth > limit) found.push("본문이 가로로 넘침");
    for (const element of document.body.querySelectorAll<HTMLElement>("*")) {
      if (!element.checkVisibility({ visibilityProperty: true })) continue;
      if (element.closest("canvas, .sr-only, .maplibregl-marker")) continue;
      if (element instanceof HTMLInputElement && element.type === "range" && element.clientWidth < 60) {
        found.push(`눌린 막대: ${element.title || element.ariaLabel} ${element.clientWidth}px`);
      }
      if (element instanceof HTMLSelectElement) {
        const probe = document.createElement("span");
        probe.style.cssText = `position:absolute;visibility:hidden;white-space:nowrap;font:${getComputedStyle(element).font}`;
        document.body.append(probe);
        const widest = Math.max(...[...element.options].map((option) => ((probe.textContent = option.text), probe.offsetWidth)));
        probe.remove();
        if (widest + 20 > element.clientWidth) found.push(`잘린 선택 칸: ${element.ariaLabel} ${widest}/${element.clientWidth}`);
      }
      if (element.tagName === "H1" && element.scrollWidth > element.clientWidth + 1) {
        found.push(`버튼을 밀어낸 제목: ${element.scrollWidth}/${element.clientWidth}`);
      }
      let scrolled = false;
      for (let parent = element.parentElement; parent && !scrolled; parent = parent.parentElement) {
        scrolled = ["auto", "scroll"].includes(getComputedStyle(parent).overflowX);
      }
      const text = (element.textContent ?? "").trim().slice(0, 60);
      const box = element.getBoundingClientRect();
      if (!scrolled && box.width > 0 && box.right > limit) found.push(`화면 밖: ${element.tagName} ${text}`);
      const style = getComputedStyle(element);
      const clips = style.overflowX === "hidden" || style.overflowX === "clip" || style.textOverflow === "ellipsis";
      if (clips && element.clientWidth > 1 && element.scrollWidth > element.clientWidth + 1 && text !== "") {
        found.push(`잘림: ${element.tagName} ${text}`);
      }
    }
    return found;
  });
}

const panel = (page: Page, id: string): Locator => page.locator(`#panel-${id}`);
const toolbarButton = (page: Page, id: string): Locator => page.locator(`[aria-controls="panel-${id}"]`);
const languageSwitch = (page: Page): Locator => page.getByRole("switch", { name: "EN KO 한국어 (Korean)" });
const coordinates = (page: Page): Locator =>
  page.getByRole("contentinfo").locator("div").filter({ hasText: /^(Cursor|Center|커서|중심)/ }).first();

async function openPanel(page: Page, id: "layers" | "info" | "zone"): Promise<Locator> {
  if ((await toolbarButton(page, id).getAttribute("aria-expanded")) !== "true") await toolbarButton(page, id).click();
  await expect(panel(page, id)).toBeVisible();
  return panel(page, id);
}

async function closePanel(page: Page, id: "layers" | "info" | "cell" | "zone"): Promise<void> {
  if (!(await panel(page, id).isVisible())) return;
  await panel(page, id).getByRole("button", { name: /^(Close|닫기)$/ }).first().click();
  await expect(panel(page, id)).toBeHidden();
}

const INFO_GROUPS = ["Guide", "Please note", "Limitations", "About the maps", "Data sources"];

async function openInfoGroups(page: Page, step: string): Promise<void> {
  const info = await openPanel(page, "info");
  for (const name of INFO_GROUPS) {
    const heading = info.getByRole("button", { name, exact: true });
    if ((await heading.getAttribute("aria-expanded")) !== "true") await heading.click();
    await expect(heading).toHaveAttribute("aria-expanded", "true");
    await expectEnglishOnly(page, `${step}: ${name}`);
  }
}

const mercator = (lat: number): number => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

/** 좌표의 화면 위치. 상태 표시줄의 커서 좌표 두 곳으로 구한다. */
async function screenPoint(page: Page, lon: number, lat: number): Promise<{ x: number; y: number }> {
  const box = (await canvas(page).boundingBox())!;
  const read = async (x: number, y: number, previous: string) => {
    await page.mouse.move(x, y);
    await expect(coordinates(page)).not.toHaveText(previous, { useInnerText: true });
    const text = await coordinates(page).innerText();
    const match = /(?:Lon|경도) (\d+\.\d+)\s+(?:Lat|위도) (\d+\.\d+)/.exec(text)!;
    return { text, lon: Number(match[1]), lat: Number(match[2]) };
  };
  const p = { x: box.x + box.width * 0.3, y: box.y + box.height * 0.4 };
  const q = { x: box.x + box.width * 0.7, y: box.y + box.height * 0.7 };
  await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
  const a = await read(p.x, p.y, await coordinates(page).innerText());
  const b = await read(q.x, q.y, a.text);
  return {
    x: p.x + ((lon - a.lon) * (q.x - p.x)) / (b.lon - a.lon),
    y: p.y + ((mercator(lat) - mercator(a.lat)) * (q.y - p.y)) / (mercator(b.lat) - mercator(a.lat)),
  };
}

// ── 시험 ────────────────────────────────────────────────────────────

test.describe("지도 화면의 언어", () => {
  test("1. 첫 방문은 영어이고, 패널·격자·과거 지도·주소 어디에도 lang=ko 밖의 한글이 없다", async ({ page, baseURL }) => {
    const errors = collectErrors(page);
    const server = await open(page, baseURL!);

    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page).toHaveTitle("CHIGIS · Gyeongju Preliminary Cultural Heritage Risk Assessment GIS");
    await expect(languageSwitch(page)).toHaveAttribute("aria-checked", "false");
    await expectEnglishOnly(page, "처음 화면");

    await openInfoGroups(page, "정보");
    await closePanel(page, "info");

    const layers = await openPanel(page, "layers");
    await layers.getByRole("group", { name: "Historical map", exact: true }).getByRole("checkbox").check();
    await expect(layers.getByRole("button", { name: "Try again: historical map" })).toBeVisible();
    await expectEnglishOnly(page, "레이어와 과거 지도");

    const point = await screenPoint(page, SAMPLE.lon, SAMPLE.lat);
    await page.mouse.move(point.x, point.y);
    await expect(page.getByRole("contentinfo")).toContainText("Overall risk 97 Very high");
    await expectEnglishOnly(page, "가리킨 격자");
    await page.mouse.click(point.x, point.y);
    const cell = panel(page, "cell");
    await expect(cell).toContainText("Test heritage 1");
    await expect(cell.locator('[lang="ko"]', { hasText: "시험용 유산 1" }).first()).toBeVisible();
    await expectEnglishOnly(page, "격자 상세");

    const search = page.getByRole("search");
    await search.getByRole("textbox").fill("없는 곳");
    await search.getByRole("textbox").press("Enter");
    await expect(search).toContainText("Nothing found.");
    await expectEnglishOnly(page, "찾지 못한 주소");
    await search.getByRole("textbox").fill("시험로 30");
    await search.getByRole("textbox").press("Enter");
    await expect(search.getByRole("button", { name: /시험로 30/ })).toBeVisible();
    await expectEnglishOnly(page, "주소 결과");
    await search.getByRole("button", { name: /시험로 30/ }).click();
    await expect(page.getByRole("region", { name: "Selected address" })).toBeVisible();
    await expectEnglishOnly(page, "고른 주소");

    await openPanel(page, "zone");
    await expectEnglishOnly(page, "개발 구역 패널");

    expect(server.requests.length).toBeGreaterThan(0);
    expect(server.requests.filter((request) => request.language !== "en")).toEqual([]);
    expect(errors.pageErrors).toEqual([]);
  });

  test("2. 오류와 빈 상태, 대체 배경의 안내도 영어다", async ({ page, baseURL }) => {
    await blockExternalRequests(page, baseURL!);
    const server = await serve(page);
    server.set({ meta: "not_ready", health: "offline", cell: "outside" });
    await page.route(`https://${BASEMAP_HOST}/**`, (route) => route.abort("internetdisconnected"));
    await page.goto("/");
    await expectMapState(page, "fallback");

    await expect(page.getByRole("contentinfo")).toContainText("Server not connected");
    await openPanel(page, "layers");
    await expectEnglishOnly(page, "분석 없음과 대체 배경");
    await openInfoGroups(page, "분석 없는 정보");
    await closePanel(page, "info");

    await mapContainer(page).click({ position: { x: 300, y: 300 } });
    await expect(panel(page, "cell")).toContainText("English server text");
    await expectEnglishOnly(page, "경계 밖");
  });

  test("3. 한국어로 바꿔도 지도, 고른 격자, 연 패널, 적던 글, 초점이 남고, 새로 고쳐도 한국어다", async ({ page, baseURL }) => {
    const server = await open(page, baseURL!);
    await page.getByRole("button", { name: "Zoom in" }).click();
    await page.getByRole("button", { name: "Zoom in" }).click();
    await settledScale(page);
    const box = (await canvas(page).boundingBox())!;
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    const cell = panel(page, "cell");
    await expect(cell).toContainText("Test heritage 1");
    await openPanel(page, "layers");
    const input = page.getByRole("search").getByRole("textbox");
    await input.fill("적던 글");
    await canvas(page).evaluate((element) => element.setAttribute("data-kept", "yes"));
    await page.mouse.move(box.x + box.width / 2, 20);
    const scale = await scaleText(page).innerText();
    const center = (await coordinates(page).innerText()).match(/\d+\.\d+/g);
    const cellId = CELL.cell_id;
    await expect(cell).toContainText(cellId);

    await languageSwitch(page).click();

    await expect(page.locator("html")).toHaveAttribute("lang", "ko");
    await expect(page).toHaveTitle("CHIGIS · 경주시 문화유산 사전 검토");
    await expect(languageSwitch(page)).toHaveAttribute("aria-checked", "true");
    await expect(languageSwitch(page)).toBeFocused();
    await expect(page.getByRole("status").filter({ hasText: "언어: 한국어" })).toBeAttached();
    await expect(cell).toContainText("시험용 유산 1");
    await expect(cell).toContainText(cellId);
    await expect(panel(page, "layers")).toBeVisible();
    await expect(input).toHaveValue("적던 글");
    await expect(canvas(page)).toHaveAttribute("data-kept", "yes");
    await expect(page.getByRole("button", { name: "확대" })).toBeVisible();
    expect(await scaleText(page).innerText()).toBe(scale);
    expect((await coordinates(page).innerText()).match(/\d+\.\d+/g)).toEqual(center);
    expect(server.requests.filter((request) => request.path === "/api/v1/cells/at").map((r) => r.language)).toEqual([
      "en",
      "ko",
    ]);

    await page.reload();
    await expectMapState(page, "ready");
    // 잠깐 한국어였다가 되돌아가는 것을 잡아야 하므로, 맞기를 기다리지 않고 준비된 때의 제목을 읽는다.
    expect(await page.title()).toBe(messagesKo.app.documentTitle);
    await expect(page.locator("html")).toHaveAttribute("lang", "ko");
    await expect(languageSwitch(page)).toHaveAttribute("aria-checked", "true");

    await languageSwitch(page).press("Space");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("status").filter({ hasText: "Language: English" })).toBeAttached();
    await expectEnglishOnly(page, "다시 영어");
  });

  for (const width of [1440, 1024, 768, 700, 640, 390, 360]) {
    test(`4. ${width}px 영어 화면에서 잘리거나 가로로 넘치지 않는다`, async ({ page, baseURL }) => {
      await page.setViewportSize({ width, height: width < 640 ? 780 : 900 });
      await open(page, baseURL!);
      await expect.poll(() => spilled(page), { message: "처음 화면" }).toEqual([]);
      const bar = (await page.getByRole("banner").boundingBox())!;
      expect(bar.height, "도구 막대는 한 줄").toBeLessThan(60);

      await openPanel(page, "layers");
      await expect.poll(() => spilled(page), { message: "레이어" }).toEqual([]);
      await closePanel(page, "layers");
      await openInfoGroups(page, "정보");
      await expect.poll(() => spilled(page), { message: "정보" }).toEqual([]);
      await closePanel(page, "info");

      const zone = await openPanel(page, "zone");
      await zone.getByRole("button", { name: "Make from address or coordinates" }).click();
      await zone.getByRole("button", { name: "Import from file" }).click();
      await expect.poll(() => spilled(page), { message: "개발 구역" }).toEqual([]);
      await closePanel(page, "zone");

      const box = (await canvas(page).boundingBox())!;
      await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
      await expect(panel(page, "cell")).toContainText("Test heritage 1");
      await expect.poll(() => spilled(page), { message: "격자 상세" }).toEqual([]);
      await closePanel(page, "cell");

      const search = page.getByRole("search");
      await search.getByRole("textbox").fill("시험로 30");
      await search.getByRole("textbox").press("Enter");
      await expect(search.getByRole("button", { name: /시험로 30/ })).toBeVisible();
      await expect.poll(() => spilled(page), { message: "주소 결과" }).toEqual([]);
    });
  }

  test("5. 768px 한국어 화면에서도 부제와 언어 스위치가 함께 한 줄에 들어간다", async ({ page, baseURL }) => {
    // 한국어 부제는 768px부터 보인다. 다른 화면 단추가 늘어 자리가 줄었으므로 그 폭에서 확인한다.
    await page.addInitScript(() => window.localStorage.setItem("chigis.language.v1", "ko"));
    await page.setViewportSize({ width: 768, height: 900 });
    await open(page, baseURL!);
    await expect(page.locator("html")).toHaveAttribute("lang", "ko");
    await expect(page.getByRole("banner").getByText(messagesKo.app.tagline, { exact: true })).toBeVisible();
    await expect.poll(() => spilled(page), { message: "한국어 처음 화면" }).toEqual([]);
    const bar = (await page.getByRole("banner").boundingBox())!;
    expect(bar.height, "도구 막대는 한 줄").toBeLessThan(60);
  });
});

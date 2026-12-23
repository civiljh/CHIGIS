import { describe, expect, it, vi } from "vitest";
import { ApiError, getHistoryMap } from "@/lib/api";
import { makeHistoryMap } from "@/lib/histmap/testing";
import { jsonResponse } from "@/test-utils/fetch";

/** docs/API.md 9장의 예시 */
const DOCUMENTED = {
  available: true,
  map: {
    title: "1:50,000 지형도 (1914–1915년 측도, 1936–1937년 수정)",
    tiles: { url: "/tiles/history.pmtiles?v=0123456789ab", min_zoom: 9, max_zoom: 14, tile_size: 512, bounds: [129.0, 35.67, 129.51, 36.0] },
    sheets: [{ id: "jx966fj0824", name: "慶州", name_ko: "경주", surveyed: 1915, revised: 1936, source_url: "https://purl.stanford.edu/jx966fj0824" }],
    position_check: { points: 11, median_m: 32, max_m: 68 },
    land_covered_percent: 91.1,
    attribution: ["스탠퍼드대학교 도서관 (원자료: 조선총독부·육지측량부)"],
    license: "Public Domain Mark 1.0",
    retrieved_at: "2026-12-23T00:00:00Z",
    notes: ["위치 차이는 산봉우리 11곳에서 잰 값입니다. 옛 지도의 위치는 수십 m 어긋날 수 있습니다."],
  },
};

const answering = (response: () => Response) => vi.fn<typeof fetch>(async () => response());
const html = (status: number) => () =>
  new Response("<!DOCTYPE html><html><body>화면</body></html>", { status, headers: { "Content-Type": "text/html" } });

async function failure(response: () => Response): Promise<ApiError> {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const error: unknown = await getHistoryMap({ fetchFn: answering(response) }).catch((caught: unknown) => caught);
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

describe("getHistoryMap", () => {
  it("문서의 예시를 그대로 돌려주고, 정해진 주소로 묻는다", async () => {
    const fetchFn = answering(() => jsonResponse(DOCUMENTED));
    await expect(getHistoryMap({ fetchFn })).resolves.toEqual(DOCUMENTED);
    expect(fetchFn).toHaveBeenCalledExactlyOnceWith("/api/v1/history-map", expect.objectContaining({ method: "GET" }));
  });

  it("만들지 않았으면 없음을 돌려준다", async () => {
    const body = { available: false, map: null };
    await expect(getHistoryMap({ fetchFn: answering(() => jsonResponse(body)) })).resolves.toEqual(body);
  });

  it.each([
    ["이 주소를 모르는 서버의 404(JSON)", () => jsonResponse({ error: { code: "not_found", message: "없음", details: null } }, { status: 404 })],
    ["화면 파일만 올린 서버의 404(HTML)", html(404)],
    ["화면 파일만 올린 서버의 200(HTML)", html(200)],
  ])("%s는 콘솔에 남기지 않고 없음으로 본다", async (_, response) => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(getHistoryMap({ fetchFn: answering(response) })).resolves.toEqual({ available: false, map: null });
    expect(error).not.toHaveBeenCalled();
  });

  it("지도 파일이 깨졌으면(503) 서버의 문장으로 알린다", async () => {
    const error = await failure(() =>
      jsonResponse({ error: { code: "data_not_ready", message: "과거 지도 파일을 사용할 수 없습니다.", details: null } }, { status: 503 }),
    );
    expect(error).toMatchObject({ kind: "server", status: 503, code: "data_not_ready", message: "과거 지도 파일을 사용할 수 없습니다." });
  });

  it("오류 상태의 HTML은 없음이 아니라 오류다", async () => {
    await expect(failure(html(502))).resolves.toMatchObject({ kind: "server", status: 502 });
  });

  const map = DOCUMENTED.map;
  const sheet = map.sheets[0]!;
  it.each<[string, unknown]>([
    ["있다는데 지도가 없다", { available: true, map: null }],
    ["없다는데 지도가 있다", { available: false, map }],
    ["available이 없다", { map }],
    ["줌이 문자열이다", { available: true, map: { ...map, tiles: { ...map.tiles, min_zoom: "9" } } }],
    ["범위가 셋뿐이다", { available: true, map: { ...map, tiles: { ...map.tiles, bounds: [129, 35, 130] } } }],
    ["타일 주소가 다른 곳이다", { available: true, map: { ...map, tiles: { ...map.tiles, url: "https://tiles.example.test/a.pmtiles" } } }],
    ["타일 주소가 //로 시작한다", { available: true, map: { ...map, tiles: { ...map.tiles, url: "//tiles.example.test/a.pmtiles" } } }],
    ["원본 주소가 http(s)가 아니다", { available: true, map: { ...map, sheets: [{ ...sheet, source_url: "javascript:alert(1)" }] } }],
    ["도엽이 없다", { available: true, map: { ...map, sheets: [] } }],
    ["설명이 빠졌다", { available: true, map: { ...map, notes: undefined } }],
    ["받은 날이 날짜가 아니다", { available: true, map: { ...map, retrieved_at: "어제" } }],
  ])("%s: 형식 오류", async (_, body) => {
    await expect(failure(() => jsonResponse(body))).resolves.toMatchObject({ kind: "format" });
  });

  it("시험용 응답도 형식 확인을 통과한다", async () => {
    const body = { available: true, map: makeHistoryMap() };
    await expect(getHistoryMap({ fetchFn: answering(() => jsonResponse(body)) })).resolves.toEqual(body);
  });
});

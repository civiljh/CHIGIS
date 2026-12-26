import { afterEach, describe, expect, it, vi } from "vitest";
import { makeMatch, makePlace, makeResponse } from "@/lib/address/testing";
import { jsonResponse } from "@/test-utils/fetch";
import { ApiError } from "./errors";
import { searchAddresses, type AddressSearchResponse, type PlaceBasis } from "./addresses";

const answer = (body: unknown, init?: ResponseInit) => vi.fn(async () => jsonResponse(body, init));

const search = (body: unknown, query = "시험로 14-2") => searchAddresses(query, { fetchFn: answer(body) });

/** 형식 오류가 난 항목의 위치 */
async function failedPath(body: unknown): Promise<string | null> {
  const error = await search(body).then(
    () => null,
    (reason: unknown) => reason,
  );
  return error instanceof ApiError && error.kind === "format" ? error.path : null;
}

const without = (value: object, key: string): Record<string, unknown> =>
  Object.fromEntries(Object.entries(value).filter(([name]) => name !== key));

const withPlace = (basis: PlaceBasis, overrides: Record<string, unknown>) =>
  makeResponse({ matches: [makeMatch(basis, { place: { ...makePlace(basis), ...overrides } })] });

afterEach(() => vi.useRealTimers());

describe("주소 찾기 요청", () => {
  it("적은 글자와 건수를 주소에 담아 보낸다", async () => {
    const fetchFn = answer(makeResponse());

    await searchAddresses("시험로 14-2 & 가상동", { fetchFn });

    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url.startsWith("/api/v1/addresses/search?")).toBe(true);
    expect(new URLSearchParams(url.split("?")[1]).get("q")).toBe("시험로 14-2 & 가상동");
    expect(new URLSearchParams(url.split("?")[1]).get("limit")).toBe("10");
    expect(init).toMatchObject({ method: "GET", cache: "no-store" });
  });

  it("문서의 모양이면 그대로 돌려준다", async () => {
    const body = makeResponse({ matches: [makeMatch("entrance"), makeMatch("road_shape"), makeMatch("town")], total: 3 });

    await expect(search(body)).resolves.toEqual(body);
  });

  it("질의가 null인 '없음'과 도로 이름을 받는다", async () => {
    const body = makeResponse({ outcome: "none", query: null, total: 0, matches: [], roads: ["시험로", "가상로"] });

    await expect(search(body)).resolves.toEqual(body);
  });

  it("주소가 없는 서버(404)와 화면만 있는 서버는 자료가 없는 것으로 다룬다", async () => {
    const none: AddressSearchResponse = {
      available: false,
      outcome: "none",
      query: null,
      total: 0,
      matches: [],
      roads: [],
    };

    const missing = await searchAddresses("가", { fetchFn: answer({ detail: "Not Found" }, { status: 404 }) });
    const html = await searchAddresses("가", {
      fetchFn: vi.fn(async () => new Response("<!doctype html><title>x</title>", { status: 200 })),
    });

    expect(missing).toEqual(none);
    expect(html).toEqual(none);
  });

  it("503은 서버의 문장을 쓰는 오류다", async () => {
    const fetchFn = answer(
      { error: { code: "data_not_ready", message: "주소 자료가 깨졌습니다.", details: null } },
      { status: 503 },
    );

    await expect(searchAddresses("가", { fetchFn })).rejects.toMatchObject({
      kind: "server",
      status: 503,
      code: "data_not_ready",
      message: "주소 자료가 깨졌습니다.",
    });
  });

  it("20초를 기다려도 답이 없으면 시간 초과다", async () => {
    vi.useFakeTimers();
    const fetchFn = vi.fn(
      (_url: unknown, init?: RequestInit) =>
        new Promise<Response>((_, reject) => init?.signal?.addEventListener("abort", () => reject(new Error("abort")))),
    );
    const pending = searchAddresses("가", { fetchFn: fetchFn as unknown as typeof fetch });
    const outcome = expect(pending).rejects.toMatchObject({ kind: "timeout" });

    await vi.advanceTimersByTimeAsync(20_000);

    await outcome;
  });
});

describe("주소 응답의 형식 확인", () => {
  const response = makeResponse();
  const [match] = response.matches;

  it.each(Object.keys(response))("%s 항목이 빠지면 형식 오류다", async (key) => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(failedPath(without(response, key))).resolves.toBe(key);
  });

  it.each(Object.keys(match!))("결과의 %s 항목이 빠지면 형식 오류다", async (key) => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(failedPath({ ...response, matches: [without(match!, key)] })).resolves.toBe(`matches[0].${key}`);
  });

  it.each(Object.keys(match!.place))("자리의 %s 항목이 빠지면 형식 오류다", async (key) => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const body = { ...response, matches: [{ ...match!, place: without(match!.place, key) }] };

    await expect(failedPath(body)).resolves.toBe(`matches[0].place.${key}`);
  });

  it.each([
    ["available", "yes"],
    ["outcome", "maybe"],
    ["total", -1],
    ["total", 1.5],
    ["matches", "없음"],
    ["roads", [1]],
    ["query", { kind: "zip", name: "가", number: null }],
  ])("%s 값이 %j이면 형식 오류다", async (key, value) => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(failedPath({ ...response, [key]: value })).resolves.not.toBeNull();
  });

  it.each([
    ["범위만 아는데 좌표가 있다", withPlace("town", { lon: 129.2, lat: 35.8 }), "lon"],
    ["범위만 아는데 위도만 있다", withPlace("town", { lat: 35.8 }), "lat"],
    ["범위만 아는데 이름이 없다", withPlace("district", { area_name: null }), "area_name"],
    ["범위만 아는데 거리가 있다", withPlace("withheld", { within_m: 150 }), "within_m"],
    ["자리를 아는데 좌표가 없다", withPlace("shops", { lon: null }), "lon"],
    ["자리를 아는데 범위 이름이 있다", withPlace("shops", { area_name: "가상동" }), "area_name"],
    ["어림 거리가 200m다", withPlace("road_shape", { within_m: 200 }), "within_m"],
    ["어림 거리가 없다", withPlace("lots", { within_m: null }), "within_m"],
    ["건물 근처에 거리가 없다", withPlace("shops", { within_m: null }), "within_m"],
    ["출입구에 거리가 있다", withPlace("entrance", { within_m: 100 }), "within_m"],
    ["근거가 종류와 다르다", withPlace("shops", { basis: "entrance" }), "basis"],
    ["모르는 근거다", withPlace("shops", { basis: "guess" }), "basis"],
    ["네모의 서쪽이 동쪽보다 크다", withPlace("town", { bounds: [129.3, 35.79, 129.2, 35.81] }), "bounds"],
    ["네모의 값이 셋이다", withPlace("town", { bounds: [129.2, 35.8, 129.3] }), "bounds"],
    ["좌표가 숫자가 아니다", withPlace("shops", { lon: "129.2" }), "lon"],
  ])("%s", async (_name, body, field) => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    await expect(failedPath(body)).resolves.toBe(`matches[0].place.${field}`);
  });

  it("자료를 만들지 않았다면서 결과가 있다고 하면 형식 오류다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);

    await expect(failedPath(makeResponse({ available: false }))).resolves.toBe("outcome");
    await expect(
      failedPath(makeResponse({ available: false, outcome: "none", total: 0, matches: [], roads: ["가상로"] })),
    ).resolves.toBe("outcome");
    await expect(failedPath(makeResponse({ outcome: "none" }))).resolves.toBe("matches");
  });

  it("오류를 알려도 콘솔에는 항목의 위치만 남기고 적은 글자는 남기지 않는다", async () => {
    const errors = vi.spyOn(console, "error").mockImplementation(() => undefined);

    await search(without(response, "outcome"), "시험로 비밀번호 14-2").catch(() => undefined);

    const logged = errors.mock.calls.flat().join(" ");
    expect(logged).toContain("outcome");
    expect(logged).not.toContain("비밀번호");
    expect(logged).not.toContain("129.2");
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, analyzeZone, getCell, getCellAt, getMeta, isAbortError, type ZoneRequest } from "@/lib/api";
import { apiMessages } from "@/lib/api/messages.ko";
import { makeCell, makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const ZONE_REQUEST: ZoneRequest = {
  name: "시험 구역",
  geometry: { type: "Polygon", coordinates: [[[129.3, 35.9], [129.303, 35.9], [129.303, 35.902], [129.3, 35.9]]] },
  buffer_m: 300,
  conditions: { development_type: "housing", excavation_depth_m: null },
};

/** 좌표와 격자 ID. 오류 문장, `path`, 콘솔에 나오면 안 된다. */
const POSITION = { lon: 129.123456, lat: 35.654321 };
const CELL_ID = "100m_E1234500_N1765400";
const SECRETS = ["129.1234", "35.6543", CELL_ID, "1234500", "1765400"];

const CALLS = {
  getMeta: (options: Parameters<typeof getMeta>[0]) => getMeta(options),
  getCellAt: (options: Parameters<typeof getMeta>[0]) => getCellAt(POSITION, options),
  getCell: (options: Parameters<typeof getMeta>[0]) => getCell(CELL_ID, options),
  analyzeZone: (options: Parameters<typeof getMeta>[0]) => analyzeZone(ZONE_REQUEST, options),
};
const CALL_NAMES = Object.keys(CALLS) as (keyof typeof CALLS)[];

/** 요청의 `signal`이 취소될 때까지 답하지 않는 fetch */
function hangingFetch() {
  return vi.fn(
    (_input: RequestInfo | URL, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        const fail = () => reject(new DOMException("The operation was aborted.", "AbortError"));
        if (init?.signal?.aborted) fail();
        init?.signal?.addEventListener("abort", fail);
      }),
  );
}

/** 상태와 머리글은 왔지만 본문을 다 받지 못하는 응답 */
function brokenBodyFetch(status: number, reason: Error) {
  return vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
    const body = new ReadableStream({
      start(controller) {
        if (reason.name === "AbortError") {
          init?.signal?.addEventListener("abort", () => controller.error(reason));
        } else {
          controller.error(reason);
        }
      },
    });
    return new Response(body, { status });
  });
}

async function errorOf(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.then(
    () => {
      throw new Error("실패해야 합니다.");
    },
    (reason: unknown) => reason,
  );
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

const serverError = (status: number, code: string, message: string, details: unknown = null) =>
  vi.fn(async () => jsonResponse({ error: { code, message, details } }, { status }));

const spyOnConsoleError = () => vi.spyOn(console, "error").mockImplementation(() => {});
let consoleError: ReturnType<typeof spyOnConsoleError>;

beforeEach(() => {
  consoleError = spyOnConsoleError();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("정상 응답", () => {
  it("getMeta는 분석 정보를 GET으로 받는다", async () => {
    const fetchFn = vi.fn(async () => jsonResponse(makeMeta()));

    await expect(getMeta({ fetchFn })).resolves.toEqual(makeMeta());

    expect(fetchFn).toHaveBeenCalledTimes(1);
    expect(fetchFn).toHaveBeenCalledWith(
      "/api/v1/meta",
      expect.objectContaining({ method: "GET", cache: "no-store", credentials: "same-origin" }),
    );
  });

  it("getCellAt은 경도, 위도를 질의로 보낸다", async () => {
    const fetchFn = vi.fn(async () => jsonResponse(makeCell()));

    await expect(getCellAt({ lon: 129.3, lat: 35.9 }, { fetchFn })).resolves.toEqual(makeCell());

    expect(fetchFn).toHaveBeenCalledWith("/api/v1/cells/at?lon=129.3&lat=35.9", expect.objectContaining({ method: "GET" }));
  });

  it("getCell은 격자 ID를 주소에 넣는다(특수 문자는 바꿔 적는다)", async () => {
    const fetchFn = vi.fn(async () => jsonResponse(makeCell()));

    await getCell("100m_E1000000_N1700000", { fetchFn });
    await getCell("a/b?c", { fetchFn });

    expect(fetchFn).toHaveBeenNthCalledWith(1, "/api/v1/cells/100m_E1000000_N1700000", expect.anything());
    expect(fetchFn).toHaveBeenNthCalledWith(2, "/api/v1/cells/a%2Fb%3Fc", expect.anything());
  });

  it("analyzeZone은 요청을 JSON 본문으로 POST한다", async () => {
    const fetchFn = vi.fn<typeof fetch>(async () => jsonResponse(makeZoneAnalysis()));

    await expect(analyzeZone(ZONE_REQUEST, { fetchFn })).resolves.toEqual(makeZoneAnalysis());

    const [url, init] = fetchFn.mock.calls[0] ?? [];
    expect(url).toBe("/api/v1/zones/analyze");
    expect(init?.method).toBe("POST");
    expect(new Headers(init?.headers).get("content-type")).toBe("application/json");
    expect(JSON.parse(String(init?.body))).toEqual(ZONE_REQUEST);
  });

  it("fetchFn을 주지 않으면 전역 fetch를 쓴다", async () => {
    const fetchMock = stubFetch({ "/api/v1/meta": () => jsonResponse(makeMeta()) });

    await expect(getMeta()).resolves.toMatchObject({ analysis: { data_status: "simulated" } });

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("끝나면 타이머를 남기지 않는다", async () => {
    vi.useFakeTimers();
    await getMeta({ fetchFn: vi.fn(async () => jsonResponse(makeMeta())) });
    await getMeta({ fetchFn: serverError(503, "data_not_ready", "준비 전") }).catch(() => {});

    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("서버 오류", () => {
  it.each([
    [503, "data_not_ready", "분석 데이터가 아직 없습니다."],
    [404, "water_cell", "수면으로 분류되어 분석하지 않은 위치입니다."],
    [422, "zone_too_large", "구역이 너무 넓습니다."],
    [500, "internal_error", "서버에서 오류가 발생했습니다."],
  ])("%s %s는 서버의 문장과 코드를 쓴다", async (status, code, message) => {
    const error = await errorOf(getCellAt(POSITION, { fetchFn: serverError(status, code, message) }));

    expect(error).toMatchObject({ kind: "server", status, code, message, details: null, path: null });
  });

  it("details를 그대로 담는다", async () => {
    const details = { reason: "선이 서로 교차합니다." };
    const fetchFn = serverError(422, "zone_invalid_geometry", "구역 모양이 올바르지 않습니다.", details);

    const error = await errorOf(analyzeZone(ZONE_REQUEST, { fetchFn }));

    expect(error.details).toEqual(details);
  });

  it.each([
    ["JSON이 아닌 본문", new Response("<html>502</html>", { status: 502 })],
    ["빈 본문", new Response("", { status: 500 })],
    ["형식이 다른 본문", jsonResponse({ detail: "Not Found" }, { status: 404 })],
    ["오류 본문의 항목 종류가 다름", jsonResponse({ error: { code: 1, message: "x" } }, { status: 500 })],
  ])("%s이면 일반 문장을 쓴다", async (_name, response) => {
    const error = await errorOf(getMeta({ fetchFn: vi.fn(async () => response) }));

    expect(error).toMatchObject({ kind: "server", status: response.status, code: null, details: null });
    expect(error.message).toBe(apiMessages.server);
  });
});

describe("문장이 빈 서버 오류", () => {
  it("일반 문장을 쓰고 코드는 남긴다", async () => {
    const error = await errorOf(getMeta({ fetchFn: serverError(500, "internal_error", " ") }));

    expect(error).toMatchObject({ kind: "server", status: 500, code: "internal_error", message: apiMessages.server });
  });
});

describe("형식 오류", () => {
  it("본문이 JSON이 아니면 format", async () => {
    const fetchFn = vi.fn(async () => new Response("<html></html>", { status: 200 }));

    const error = await errorOf(getMeta({ fetchFn }));

    expect(error).toMatchObject({ kind: "format", status: 200, path: "body", message: apiMessages.format });
    expect(consoleError).toHaveBeenCalledTimes(1);
  });

  it("문서와 다르면 위치를 담고 콘솔에 위치만 한 번 남긴다", async () => {
    const meta = makeMeta();
    const body = { ...meta, grid: { ...meta.grid, cell_count: "131358" } };
    const fetchFn = vi.fn(async () => jsonResponse(body));

    const error = await errorOf(getMeta({ fetchFn }));

    expect(error).toMatchObject({ kind: "format", path: "grid.cell_count", code: null, details: null });
    expect(error.message).toBe(apiMessages.format);
    expect(consoleError).toHaveBeenCalledTimes(1);
    expect(consoleError.mock.calls[0]).toEqual(["서버 응답 형식 오류: grid.cell_count"]);
  });

  it("다른 오류는 콘솔에 남기지 않는다", async () => {
    await errorOf(getMeta({ fetchFn: serverError(503, "data_not_ready", "준비 전") }));
    await errorOf(getMeta({ fetchFn: vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))) }));

    expect(consoleError).not.toHaveBeenCalled();
  });
});

describe("연결 실패", () => {
  it.each(CALL_NAMES)("%s: fetch가 거부되면 network", async (name) => {
    const fetchFn = vi.fn(async () => Promise.reject(new TypeError(`Failed to fetch ${CELL_ID}`)));

    const error = await errorOf(CALLS[name]({ fetchFn }));

    expect(error).toMatchObject({ kind: "network", status: null, code: null, path: null });
    expect(error.message).toBe(apiMessages.network);
  });

  it.each([200, 500])("본문을 받다가 끊겨도 network(HTTP %s)", async (status) => {
    const fetchFn = brokenBodyFetch(status, new TypeError("network error"));

    const error = await errorOf(getMeta({ fetchFn }));

    expect(error.kind).toBe("network");
  });
});

describe("시간 초과", () => {
  it.each([
    ["getMeta", 20_000],
    ["getCellAt", 20_000],
    ["getCell", 20_000],
    ["analyzeZone", 30_000],
  ] as const)("%s의 기본 대기 시간은 %sms", async (name, limit) => {
    vi.useFakeTimers();
    const fetchFn = hangingFetch();
    const outcome = errorOf(CALLS[name]({ fetchFn }));
    const settled = vi.fn();
    void outcome.finally(settled);

    await vi.advanceTimersByTimeAsync(limit - 1);
    expect(settled).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);

    const error = await outcome;
    expect(error).toMatchObject({ kind: "timeout", status: null, message: apiMessages.timeout });
    expect(isAbortError(error)).toBe(false);
    expect(fetchFn.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
  });

  it("timeoutMs를 주면 그 시간을 쓴다", async () => {
    vi.useFakeTimers();
    const outcome = errorOf(getMeta({ fetchFn: hangingFetch(), timeoutMs: 100 }));

    await vi.advanceTimersByTimeAsync(100);

    expect((await outcome).kind).toBe("timeout");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("본문을 받는 동안 시간이 다 되어도 timeout", async () => {
    vi.useFakeTimers();
    const fetchFn = brokenBodyFetch(200, new DOMException("aborted", "AbortError"));
    const outcome = errorOf(getMeta({ fetchFn, timeoutMs: 100 }));

    await vi.advanceTimersByTimeAsync(100);

    expect((await outcome).kind).toBe("timeout");
  });
});

describe("취소", () => {
  it.each(CALL_NAMES)("%s: 취소하면 요청을 멈추고 AbortError로 끝난다", async (name) => {
    const controller = new AbortController();
    const fetchFn = hangingFetch();
    const outcome = CALLS[name]({ fetchFn, signal: controller.signal });

    controller.abort();

    const error = await outcome.then(() => null, (reason: unknown) => reason);
    expect(isAbortError(error)).toBe(true);
    expect(error).not.toBeInstanceOf(ApiError);
    expect(fetchFn.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
  });

  it("이미 취소한 신호를 주면 요청하지 않는다", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetchFn = vi.fn();

    const error = await getMeta({ fetchFn, signal: controller.signal }).then(() => null, (reason: unknown) => reason);

    expect(isAbortError(error)).toBe(true);
    expect(fetchFn).not.toHaveBeenCalled();
  });

  it("본문을 받는 동안 취소해도 AbortError", async () => {
    const controller = new AbortController();
    const fetchFn = brokenBodyFetch(200, new DOMException("aborted", "AbortError"));
    const outcome = getMeta({ fetchFn, signal: controller.signal });
    await vi.waitFor(() => expect(fetchFn).toHaveBeenCalled());

    controller.abort();

    const error = await outcome.then(() => null, (reason: unknown) => reason);
    expect(isAbortError(error)).toBe(true);
  });

  it("취소를 모르는 fetch가 늦게 답해도 AbortError", async () => {
    const controller = new AbortController();
    let respond: (response: Response) => void = () => {};
    const fetchFn = vi.fn(() => new Promise<Response>((resolve) => (respond = resolve)));
    const outcome = getMeta({ fetchFn, signal: controller.signal });

    controller.abort();
    respond(jsonResponse(makeMeta()));

    const error = await outcome.then(() => null, (reason: unknown) => reason);
    expect(isAbortError(error)).toBe(true);
  });

  it("취소를 여러 요청이 나눠 써도 된다", async () => {
    const controller = new AbortController();
    const fetchFn = hangingFetch();
    const outcomes = [getMeta({ fetchFn, signal: controller.signal }), getCell(CELL_ID, { fetchFn, signal: controller.signal })];

    controller.abort();

    for (const result of await Promise.allSettled(outcomes)) {
      expect(result.status).toBe("rejected");
      expect(isAbortError((result as PromiseRejectedResult).reason)).toBe(true);
    }
  });
});

describe("isAbortError", () => {
  it("취소만 참이다", () => {
    expect(isAbortError(new DOMException("x", "AbortError"))).toBe(true);
    expect(isAbortError(new ApiError("timeout", "x"))).toBe(false);
    expect(isAbortError(new TypeError("x"))).toBe(false);
    expect(isAbortError(null)).toBe(false);
    expect(isAbortError("AbortError")).toBe(false);
  });
});

describe("좌표와 격자 ID를 남기지 않는다", () => {
  const failures: [string, () => typeof fetch][] = [
    ["연결 실패", () => vi.fn(async () => Promise.reject(new TypeError(`fetch failed for ${CELL_ID} ${POSITION.lon}`)))],
    ["JSON이 아닌 오류 본문", () => vi.fn(async () => new Response(`${CELL_ID} ${POSITION.lon},${POSITION.lat}`, { status: 500 }))],
    ["JSON이 아닌 정상 본문", () => vi.fn(async () => new Response(`${CELL_ID} ${POSITION.lon}`, { status: 200 }))],
    ["형식 오류", () => vi.fn(async () => jsonResponse({ cell_id: CELL_ID, center: POSITION }))],
  ];

  it.each(failures)("%s: 문장, path, 콘솔", async (_name, makeFetch) => {
    for (const call of [CALLS.getCellAt, CALLS.getCell, CALLS.analyzeZone]) {
      const error = await errorOf(call({ fetchFn: makeFetch() }));
      const logged = consoleError.mock.calls.map((args) => args.join(" "));
      for (const text of [error.message, error.path ?? "", ...logged]) {
        for (const secret of SECRETS) expect(text).not.toContain(secret);
      }
      expect(error.cause).toBeUndefined();
    }
  });
});

describe("오류 문장", () => {
  it("한국어로 무엇을 하면 되는지 알리고 개발 용어를 쓰지 않는다", () => {
    for (const message of Object.values(apiMessages)) {
      expect(message).toMatch(/[가-힣]/);
      expect(message).toMatch(/해 주세요\.$/);
      expect(message).not.toMatch(/API|JSON|null|fetch|HTTP/i);
    }
  });
});

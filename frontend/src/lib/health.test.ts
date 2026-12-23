import { afterEach, describe, expect, it, vi } from "vitest";
import { HEALTH_TIMEOUT_MS, HEALTH_URL, fetchServerStatus } from "@/lib/health";

function jsonResponse(body: unknown, init?: ResponseInit): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
    ...init,
  });
}

function hangingFetch(): typeof fetch {
  return ((_input: RequestInfo | URL, init?: RequestInit) =>
    new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener("abort", () => {
        reject(new DOMException("The operation was aborted.", "AbortError"));
      });
    })) as typeof fetch;
}

describe("fetchServerStatus", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("상태 확인 주소는 /api/v1/health이다", () => {
    expect(HEALTH_URL).toBe("/api/v1/health");
  });

  it("data_ready가 true이면 ready", async () => {
    const fetchFn = vi.fn(async () =>
      jsonResponse({ status: "ok", app: "CHIGIS", version: "0.1.0", data_ready: true }),
    );

    await expect(fetchServerStatus({ fetchFn })).resolves.toEqual({
      kind: "ready",
      version: "0.1.0",
    });
    expect(fetchFn).toHaveBeenCalledWith(
      "/api/v1/health",
      expect.objectContaining({ cache: "no-store" }),
    );
  });

  it("data_ready가 false이면 no-data", async () => {
    const fetchFn = vi.fn(async () =>
      jsonResponse({ status: "ok", app: "CHIGIS", version: "0.1.0", data_ready: false }),
    );

    await expect(fetchServerStatus({ fetchFn })).resolves.toEqual({
      kind: "no-data",
      version: "0.1.0",
    });
  });

  it("version이 없거나 문자열이 아니면 null", async () => {
    const fetchFn = vi.fn(async () => jsonResponse({ status: "ok", data_ready: false, version: 3 }));

    await expect(fetchServerStatus({ fetchFn })).resolves.toEqual({ kind: "no-data", version: null });
  });

  it("연결이 안 되면 unreachable", async () => {
    const fetchFn = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });

    await expect(fetchServerStatus({ fetchFn })).resolves.toEqual({ kind: "unreachable" });
  });

  it.each([
    ["HTTP 500", new Response("오류", { status: 500 })],
    ["HTTP 502(개발 서버가 백엔드에 닿지 못함)", new Response("", { status: 502 })],
    ["HTTP 404(API 없는 정적 서버)", new Response("<html></html>", { status: 404 })],
    ["JSON이 아닌 본문", new Response("<html>hello</html>", { status: 200 })],
    ["빈 객체", jsonResponse({})],
    ["배열", jsonResponse([])],
    ["status가 ok가 아님", jsonResponse({ status: "degraded", data_ready: true })],
    ["data_ready가 문자열", jsonResponse({ status: "ok", data_ready: "true" })],
    ["data_ready 누락", jsonResponse({ status: "ok" })],
  ])("%s이면 unreachable", async (_name, response) => {
    const fetchFn = vi.fn(async () => response);

    await expect(fetchServerStatus({ fetchFn })).resolves.toEqual({ kind: "unreachable" });
  });

  it("제한 시간(기본 5초) 안에 응답이 없으면 unreachable", async () => {
    vi.useFakeTimers();
    expect(HEALTH_TIMEOUT_MS).toBe(5000);
    const outcome = fetchServerStatus({ fetchFn: hangingFetch() });

    await vi.advanceTimersByTimeAsync(HEALTH_TIMEOUT_MS);

    await expect(outcome).resolves.toEqual({ kind: "unreachable" });
  });

  it("끝나면 타이머를 남기지 않는다", async () => {
    vi.useFakeTimers();
    const fetchFn = vi.fn(async () => jsonResponse({ status: "ok", data_ready: true }));

    await fetchServerStatus({ fetchFn });

    expect(vi.getTimerCount()).toBe(0);
  });

  it("호출한 쪽이 취소해도 던지지 않고 요청을 중단한다", async () => {
    const controller = new AbortController();
    const outcome = fetchServerStatus({ fetchFn: hangingFetch(), signal: controller.signal });

    controller.abort();

    await expect(outcome).resolves.toEqual({ kind: "unreachable" });
  });
});

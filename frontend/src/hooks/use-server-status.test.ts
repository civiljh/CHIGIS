import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useServerStatus } from "@/hooks/use-server-status";
import { HEALTH_WAITING_AFTER_MS, HEALTH_WAKE_TIMEOUT_MS } from "@/lib/health";

interface Call {
  signal: AbortSignal;
  answer: (response: Response) => void;
}

/** 답을 시험이 정하는 가짜 fetch. 요청이 중단되면 실제처럼 거절한다. */
function controlledFetch() {
  const calls: Call[] = [];
  const fetchMock = vi.fn(
    (_input: RequestInfo | URL, init?: RequestInit) =>
      new Promise<Response>((resolve, reject) => {
        const signal = init!.signal!;
        calls.push({ signal, answer: resolve });
        signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

const refusedFetch = () =>
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );

const health = (dataReady = true) =>
  new Response(JSON.stringify({ status: "ok", version: "0.1.0", data_ready: dataReady }));

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

async function answerWith(call: Call, response: Response) {
  await act(async () => call.answer(response));
  await pass(0);
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("서버가 켜지기를 기다리기", () => {
  it("5초 뒤에 알리고 90초까지 기다린다", () => {
    expect(HEALTH_WAITING_AFTER_MS).toBe(5000);
    expect(HEALTH_WAKE_TIMEOUT_MS).toBe(90_000);
  });

  it("5초 전에는 확인 중이고, 5초가 지나면 같은 요청의 답을 계속 기다린다", async () => {
    const { calls, fetchMock } = controlledFetch();
    const { result } = renderHook(() => useServerStatus());

    await pass(HEALTH_WAITING_AFTER_MS - 1);
    expect(result.current.status).toEqual({ kind: "checking" });

    await pass(1);
    expect(result.current.status).toEqual({ kind: "waiting" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(calls[0]!.signal.aborted).toBe(false);
  });

  it("5초 안에 답이 오면 켜지는 중을 거치지 않고, 남은 타이머가 상태를 바꾸지 않는다", async () => {
    const { calls } = controlledFetch();
    const { result } = renderHook(() => useServerStatus());

    await pass(1000);
    await answerWith(calls[0]!, health());
    expect(result.current.status).toEqual({ kind: "ready", version: "0.1.0" });

    await pass(HEALTH_WAITING_AFTER_MS);
    expect(result.current.status).toEqual({ kind: "ready", version: "0.1.0" });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("켜지는 중을 보인 뒤에 답이 오면 바로 결과를 보인다", async () => {
    const { calls } = controlledFetch();
    const { result } = renderHook(() => useServerStatus());

    await pass(49_000);
    expect(result.current.status).toEqual({ kind: "waiting" });
    await answerWith(calls[0]!, health(false));

    expect(result.current.status).toEqual({ kind: "no-data", version: "0.1.0" });
    await pass(HEALTH_WAKE_TIMEOUT_MS);
    expect(result.current.status).toEqual({ kind: "no-data", version: "0.1.0" });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("90초가 지나면 연결 안 됨이다", async () => {
    const { calls } = controlledFetch();
    const { result } = renderHook(() => useServerStatus());

    await pass(HEALTH_WAKE_TIMEOUT_MS - 1);
    expect(result.current.status).toEqual({ kind: "waiting" });

    await pass(1);
    expect(result.current.status).toEqual({ kind: "unreachable" });
    expect(calls[0]!.signal.aborted).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("연결이 바로 거절되면 바로 연결 안 됨이고, 남은 타이머가 상태를 바꾸지 않는다", async () => {
    refusedFetch();
    const { result } = renderHook(() => useServerStatus());

    await pass(0);
    expect(result.current.status).toEqual({ kind: "unreachable" });

    await pass(HEALTH_WAITING_AFTER_MS);
    expect(result.current.status).toEqual({ kind: "unreachable" });
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each([404, 500, 502])("HTTP %i도 바로 연결 안 됨이다", async (status) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("", { status })),
    );
    const { result } = renderHook(() => useServerStatus());

    await pass(0);

    expect(result.current.status).toEqual({ kind: "unreachable" });
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each([1000, 10_000])("%ims 만에 화면을 떠나면 요청을 중단하고 타이머를 남기지 않는다", async (after) => {
    const { calls } = controlledFetch();
    const { unmount } = renderHook(() => useServerStatus());
    await pass(after);

    unmount();
    await pass(0);

    expect(calls[0]!.signal.aborted).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("다시 확인을 누르면 5초와 90초를 처음부터 다시 센다", async () => {
    refusedFetch();
    const { result } = renderHook(() => useServerStatus());
    await pass(0);
    expect(result.current.status).toEqual({ kind: "unreachable" });

    controlledFetch();
    act(() => result.current.recheck());
    expect(result.current.status).toEqual({ kind: "checking" });

    await pass(HEALTH_WAITING_AFTER_MS - 1);
    expect(result.current.status).toEqual({ kind: "checking" });
    await pass(1);
    expect(result.current.status).toEqual({ kind: "waiting" });
    await pass(HEALTH_WAKE_TIMEOUT_MS - HEALTH_WAITING_AFTER_MS - 1);
    expect(result.current.status).toEqual({ kind: "waiting" });
    await pass(1);
    expect(result.current.status).toEqual({ kind: "unreachable" });
  });

  it("기다리는 중에 다시 확인하면 앞 요청을 중단하고 새 요청의 답만 보인다", async () => {
    const { calls } = controlledFetch();
    const { result } = renderHook(() => useServerStatus());
    await pass(10_000);

    act(() => result.current.recheck());
    expect(calls[0]!.signal.aborted).toBe(true);
    expect(result.current.status).toEqual({ kind: "checking" });

    await pass(HEALTH_WAITING_AFTER_MS);
    expect(result.current.status).toEqual({ kind: "waiting" });
    await answerWith(calls[1]!, health(false));
    expect(result.current.status).toEqual({ kind: "no-data", version: "0.1.0" });
  });
});

import { currentLanguage } from "./i18n/language";

export const HEALTH_URL = "/api/v1/health";
export const HEALTH_TIMEOUT_MS = 5000;
/** 상태 표시줄의 확인: 이 시간까지 답이 없으면 서버가 켜지는 중일 수 있다고 알리고 같은 요청을 더 기다린다. */
export const HEALTH_WAITING_AFTER_MS = 5000;
/** 상태 표시줄의 확인: 쉬던 서버가 켜지기를 기다리는 가장 긴 시간. 넘으면 연결 안 됨이다. */
export const HEALTH_WAKE_TIMEOUT_MS = 90_000;

/** 서버·데이터 상태. 확인 중인 상태는 화면 쪽에서 따로 다룬다. */
export type ServerStatus =
  | { kind: "unreachable" }
  | { kind: "no-data"; version: string | null }
  | { kind: "ready"; version: string | null };

export interface FetchStatusOptions {
  fetchFn?: typeof fetch;
  timeoutMs?: number;
  /** 화면을 떠날 때 요청을 중단하는 신호. 중단해도 예외를 던지지 않는다. */
  signal?: AbortSignal;
}

const UNREACHABLE: ServerStatus = { kind: "unreachable" };

function parseHealth(body: unknown): ServerStatus {
  if (typeof body !== "object" || body === null || Array.isArray(body)) return UNREACHABLE;
  const record = body as Record<string, unknown>;
  if (record["status"] !== "ok") return UNREACHABLE;
  const dataReady = record["data_ready"];
  if (typeof dataReady !== "boolean") return UNREACHABLE;
  const version = typeof record["version"] === "string" ? record["version"] : null;
  return dataReady ? { kind: "ready", version } : { kind: "no-data", version };
}

/**
 * 서버 상태를 한 번 조회한다. 연결 실패, HTTP 오류, 형식 오류, 시간 초과는 모두
 * CHIGIS 서버를 확인하지 못했다는 뜻이므로 `unreachable`로 돌려준다.
 */
export async function fetchServerStatus(options: FetchStatusOptions = {}): Promise<ServerStatus> {
  const { timeoutMs = HEALTH_TIMEOUT_MS, signal } = options;
  const fetchFn = options.fetchFn ?? globalThis.fetch.bind(globalThis);

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const forwardAbort = (): void => controller.abort();
  if (signal?.aborted) controller.abort();
  signal?.addEventListener("abort", forwardAbort, { once: true });

  try {
    const response = await fetchFn(HEALTH_URL, {
      signal: controller.signal,
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json", "Accept-Language": currentLanguage() },
    });
    if (!response.ok) return UNREACHABLE;
    return parseHealth(await response.json());
  } catch {
    return UNREACHABLE;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", forwardAbort);
  }
}

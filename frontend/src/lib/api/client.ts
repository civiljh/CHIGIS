import { currentLanguage } from "@/lib/i18n/language";
import { checkCell } from "./check-cell";
import { checkMeta } from "./check-meta";
import { checkZoneAnalysis } from "./check-zone";
import { ApiError } from "./errors";
import { apiMessages } from "./messages";
import type { CellDetail, LonLat, Meta, ZoneAnalysis, ZoneRequest } from "./types";
import { FormatError, anything, object, text, type Check } from "./validate";

export interface RequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
  fetchFn?: typeof fetch;
}

const API = "/api/v1";
const READ_TIMEOUT_MS = 20_000;
/** 서버가 처음 결과를 읽을 때 몇 초 걸릴 수 있고 구역 계산은 그보다 길다. */
const ZONE_TIMEOUT_MS = 30_000;

interface Call<T> {
  url: string;
  check: Check<T>;
  timeoutMs: number;
  /** 있으면 JSON 본문으로 POST한다. */
  body?: unknown;
  /** 있으면 이 주소를 모르는 서버(404, 화면만 올린 정적 서버가 주는 HTML)의 답 대신 이 값을 돌려준다. */
  whenMissing?: T;
}

interface Reply {
  status: number;
  ok: boolean;
  body: string;
}

export function getMeta(options?: RequestOptions): Promise<Meta> {
  return request({ url: `${API}/meta`, check: checkMeta, timeoutMs: READ_TIMEOUT_MS }, options);
}

export function getCellAt(position: LonLat, options?: RequestOptions): Promise<CellDetail> {
  const query = new URLSearchParams({ lon: String(position.lon), lat: String(position.lat) });
  return request({ url: `${API}/cells/at?${query}`, check: checkCell, timeoutMs: READ_TIMEOUT_MS }, options);
}

export function getCell(cellId: string, options?: RequestOptions): Promise<CellDetail> {
  const url = `${API}/cells/${encodeURIComponent(cellId)}`;
  return request({ url, check: checkCell, timeoutMs: READ_TIMEOUT_MS }, options);
}

export function analyzeZone(zone: ZoneRequest, options?: RequestOptions): Promise<ZoneAnalysis> {
  const url = `${API}/zones/analyze`;
  return request({ url, check: checkZoneAnalysis, timeoutMs: ZONE_TIMEOUT_MS, body: zone }, options);
}

export async function request<T>(call: Call<T>, options: RequestOptions = {}): Promise<T> {
  const reply = await send(call, options);
  if (call.whenMissing !== undefined && isMissing(reply)) return call.whenMissing;
  if (!reply.ok) throw serverError(reply);
  return readBody(reply, call.check);
}

/** 오류 상태의 HTML(프록시의 502 등)은 "없음"이 아니라 오류다. */
const isMissing = ({ status, ok, body }: Reply): boolean => status === 404 || (ok && body.trimStart().startsWith("<"));

function abortError(): DOMException {
  return new DOMException("요청을 취소했습니다.", "AbortError");
}

/**
 * 본문까지 받는다. 취소는 `AbortError`, 시간 초과와 연결 실패는 `ApiError`로 끝난다.
 * 원래 오류의 문장에는 주소가 들어 있을 수 있어 옮기지 않는다.
 */
async function send<T>({ url, body, timeoutMs }: Call<T>, options: RequestOptions): Promise<Reply> {
  const { signal } = options;
  if (signal?.aborted) throw abortError();
  const fetchFn = options.fetchFn ?? globalThis.fetch.bind(globalThis);

  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, options.timeoutMs ?? timeoutMs);
  const cancel = (): void => controller.abort();
  signal?.addEventListener("abort", cancel, { once: true });

  try {
    const response = await fetchFn(url, {
      method: body === undefined ? "GET" : "POST",
      body: body === undefined ? undefined : JSON.stringify(body),
      headers: {
        Accept: "application/json",
        // 서버가 만드는 글을 화면의 언어로 받는다(docs/API.md 12장).
        "Accept-Language": currentLanguage(),
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      cache: "no-store",
      credentials: "same-origin",
      signal: controller.signal,
    });
    const received = await response.text();
    if (signal?.aborted) throw abortError();
    return { status: response.status, ok: response.ok, body: received };
  } catch {
    if (signal?.aborted) throw abortError();
    if (timedOut) throw new ApiError("timeout", () => apiMessages.timeout);
    throw new ApiError("network", () => apiMessages.network);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", cancel);
  }
}

const errorBody = object({ error: object({ code: text, message: text, details: anything }) });

/** 서버가 준 문장을 쓴다. 본문이 문서의 오류 형식이 아니면(프록시의 502 등) 일반 문장을 쓴다. */
function serverError({ status, body }: Reply): ApiError {
  try {
    const { error } = errorBody(JSON.parse(body), "");
    const message = error.message.trim() === "" ? () => apiMessages.server : error.message;
    return new ApiError("server", message, { status, code: error.code, details: error.details });
  } catch {
    return new ApiError("server", () => apiMessages.server, { status });
  }
}

/** 개발자가 찾을 수 있게 위치만 남긴다. 값에는 좌표나 격자 ID가 있을 수 있다. */
function formatError(status: number, path: string): ApiError {
  console.error(`서버 응답 형식 오류: ${path}`);
  return new ApiError("format", () => apiMessages.format, { status, path });
}

function readBody<T>({ status, body }: Reply, check: Check<T>): T {
  let parsed: unknown;
  try {
    parsed = JSON.parse(body);
  } catch {
    throw formatError(status, "body");
  }
  try {
    return check(parsed, "");
  } catch (error) {
    if (error instanceof FormatError) throw formatError(status, error.path);
    throw error;
  }
}

/** network: 연결 실패 · timeout: 시간 초과 · server: 서버가 오류로 답함 · format: 응답 형식이 문서와 다름 */
export type ApiErrorKind = "network" | "timeout" | "server" | "format";

export interface ApiErrorInit {
  status?: number | null;
  code?: string | null;
  details?: unknown;
  path?: string | null;
}

/**
 * `message`는 사용자에게 그대로 보일 수 있는 문장이다. 서버가 준 문장은 요청한 언어 그대로이고,
 * 화면이 만드는 문장은 함수로 받아 읽는 순간의 언어로 준다.
 */
export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  /** HTTP 상태. 응답을 받지 못했으면 null */
  readonly status: number | null;
  /** 서버의 오류 코드(예: `water_cell`). 없으면 null */
  readonly code: string | null;
  /** 서버의 `details`. 없으면 null */
  readonly details: unknown;
  /** 형식 오류일 때 문제가 된 항목(예: `risk.score`). 화면에 보이지 않는다. */
  readonly path: string | null;

  constructor(kind: ApiErrorKind, message: string | (() => string), init: ApiErrorInit = {}) {
    super(typeof message === "string" ? message : undefined);
    if (typeof message === "function") {
      Object.defineProperty(this, "message", { get: message, configurable: true });
    }
    this.name = "ApiError";
    this.kind = kind;
    this.status = init.status ?? null;
    this.code = init.code ?? null;
    this.details = init.details ?? null;
    this.path = init.path ?? null;
  }
}

/** `signal`로 취소한 요청은 `ApiError`가 아니라 표준 `AbortError`로 끝난다. */
export function isAbortError(error: unknown): boolean {
  return typeof error === "object" && error !== null && "name" in error && error.name === "AbortError";
}

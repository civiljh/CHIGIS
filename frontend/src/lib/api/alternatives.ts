/** 개발 대안 분석 `POST /api/v1/alternatives/analyze` (ADR-0019). 계산만 하고 서버에 저장하지 않는다. */
import { checkAlternativeAnalysis } from "./check-alternative";
import { request, type RequestOptions } from "./client";
import type { AlternativeAnalysis, AlternativeRequest } from "./types";

/** 구역 열 개까지를 합쳐 계산하므로 구역 하나의 분석보다 오래 걸릴 수 있다. */
const ALTERNATIVE_TIMEOUT_MS = 60_000;

export function analyzeAlternative(
  alternative: AlternativeRequest,
  options?: RequestOptions,
): Promise<AlternativeAnalysis> {
  const url = "/api/v1/alternatives/analyze";
  const call = { url, check: checkAlternativeAnalysis, timeoutMs: ALTERNATIVE_TIMEOUT_MS, body: alternative };
  return request(call, options);
}

/** 서버 통신 모듈. 형식은 docs/API.md, 이름은 화면 작업의 공통 계약을 따른다. */
export * from "./types";
export { ApiError, isAbortError } from "./errors";
export type { ApiErrorInit, ApiErrorKind } from "./errors";
export { analyzeZone, getCell, getCellAt, getMeta } from "./client";
export type { RequestOptions } from "./client";

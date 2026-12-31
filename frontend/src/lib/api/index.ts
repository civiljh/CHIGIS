/** 서버 통신 모듈. 형식은 docs/API.md, 이름은 화면 작업의 공통 계약을 따른다. */
export * from "./types";
export { ApiError, isAbortError } from "./errors";
export type { ApiErrorInit, ApiErrorKind } from "./errors";
export { analyzeZone, getCell, getCellAt, getMeta } from "./client";
export type { RequestOptions } from "./client";
export { analyzeAlternative } from "./alternatives";
export { getHistoryMap } from "./history-map";
export type { HistoryMap, HistoryMapResponse, HistorySheet, HistoryTiles } from "./history-map";
export { getDatasets } from "./datasets";
export type { QualityStatus, Dataset, DatasetsResponse, QualityCheck } from "./datasets";

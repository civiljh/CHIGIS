/** 데이터 카탈로그와 수집 상태 `GET /api/v1/datasets` (docs/API.md 5장). 자료 품질 화면이 쓴다. */
import { request, type RequestOptions } from "./client";
import type { DataStatus } from "./types";
import { anything, dateText, fail, flag, list, nullable, num, object, oneOf, text, type Check } from "./validate";

export type QualityStatus = "pass" | "warn" | "fail";

export interface QualityCheck {
  check_id: string;
  status: QualityStatus;
  /** 잰 값과 기대하는 값. 문장·숫자·객체·`null` 등 검사마다 형식이 다르다. */
  value: unknown;
  expected: unknown;
  message: string;
  /** 문제가 된 항목. 서버는 50개까지 주고, 더 있으면 "… 외 N건" 한 줄을 덧붙인다. */
  items: readonly string[];
}

export interface Dataset {
  dataset_id: string;
  title: string;
  source_org: string;
  source_url: string | null;
  license: string | null;
  license_status: "confirmed" | "unconfirmed";
  attribution: readonly string[] | null;
  valid_time: string | null;
  crs: string | null;
  geometry_type: string | null;
  /** 수량(`record_count`)의 단위: 건, 화소, 장 */
  record_unit: string;
  spatial_resolution: string | null;
  data_status: DataStatus;
  sensitive_level: "public" | "restricted";
  spatial_extent: string;
  /** 계산하거나 그릴 때의 좌표계. 좌표를 쓰지 않는 자료는 `null` */
  processing_crs: string | null;
  processing: string;
  position_error: string | null;
  /** 위험도·신뢰도·불확실성 계산에 쓰는 자료인지. 지금 자료 목록의 값이며 분석 정보의 출처와는 따로다. */
  in_analysis: boolean;
  purpose: string;
  /** `in_analysis`가 `false`일 때만 있다 */
  exclusion_reason: string | null;
  notes: string | null;
  fetched: boolean;
  retrieved_at: string | null;
  record_count: number | null;
  quality: { checks: readonly QualityCheck[]; summary: { pass: number; warn: number; fail: number } } | null;
  problem: string | null;
}

export interface DatasetsResponse {
  datasets: readonly Dataset[];
}

/** 빈 글자가 아닌 문장 */
const filled: Check<string> = (value, path) => {
  const written = text(value, path);
  return written !== "" ? written : fail(path);
};

/** 링크로 여는 주소. `javascript:` 같은 것은 받지 않는다. */
const webUrl: Check<string> = (value, path) => {
  const written = text(value, path);
  return /^https?:\/\//.test(written) ? written : fail(path);
};

const qualityCheck = object({
  check_id: text,
  status: oneOf("pass", "warn", "fail"),
  value: anything,
  expected: anything,
  message: text,
  items: list(text),
});

const dataset = object({
  dataset_id: text,
  title: text,
  source_org: text,
  source_url: nullable(webUrl),
  license: nullable(text),
  license_status: oneOf("confirmed", "unconfirmed"),
  attribution: nullable(list(text)),
  valid_time: nullable(text),
  crs: nullable(text),
  geometry_type: nullable(text),
  record_unit: filled,
  spatial_resolution: nullable(text),
  data_status: oneOf("real", "simulated", "experimental", "unknown"),
  sensitive_level: oneOf("public", "restricted"),
  spatial_extent: filled,
  processing_crs: nullable(text),
  processing: filled,
  position_error: nullable(text),
  in_analysis: flag,
  purpose: filled,
  exclusion_reason: nullable(filled),
  notes: nullable(text),
  fetched: flag,
  retrieved_at: nullable(dateText),
  record_count: nullable(num),
  quality: nullable(
    object({ checks: list(qualityCheck), summary: object({ pass: num, warn: num, fail: num }) }),
  ),
  problem: nullable(text),
});

const checkDataset: Check<Dataset> = (value, path) => {
  const item = dataset(value, path);
  // 받은 자료에는 받은 시각·건수·검사가 모두 있고, 받지 않은 자료에는 모두 없다.
  for (const key of ["retrieved_at", "record_count", "quality"] as const) {
    if (item.fetched !== (item[key] !== null)) fail(path ? `${path}.${key}` : key);
  }
  // 계산에 쓰는 자료에는 쓰지 않은 까닭이 없고, 쓰지 않는 자료에는 있다.
  if (item.in_analysis !== (item.exclusion_reason === null)) {
    fail(path ? `${path}.exclusion_reason` : "exclusion_reason");
  }
  return value as Dataset;
};

const checkDatasets: Check<DatasetsResponse> = object({ datasets: list(checkDataset) });

export function getDatasets(options?: RequestOptions): Promise<DatasetsResponse> {
  return request({ url: "/api/v1/datasets", check: checkDatasets, timeoutMs: 20_000 }, options);
}

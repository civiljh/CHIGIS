/**
 * 위성 임베딩 비교 `GET /api/v1/embedding` (docs/API.md 10장, ADR-0011).
 * 비율은 빼 놓은 유산 가운데 그 면적에 들어온 비율이며 확률이 아니다. 위험도 계산에는 쓰지 않는다.
 * 서버는 이 결과가 지금 분석의 것인지 검사하지 않으므로 화면이 `analysis_id`를 견준다.
 */
import { request, type RequestOptions } from "./client";
import { dateText, fail, flag, list, nullable, num, object, oneEach, oneOf, text, type Check } from "./validate";

export type EmbeddingModelKey = "current" | "ring" | "own";
/** 지금 방식과 견주는 두 방법 */
export type EmbeddingComparedKey = Exclude<EmbeddingModelKey, "current">;

export interface EmbeddingSource {
  dataset_id: string;
  title: string;
  year: number;
  license: string;
  attribution: readonly string[];
  source_url: string;
  resolution_m: number;
  dimensions: number;
  file_sha256: string;
}

export interface EmbeddingFeatureSummary {
  cells: number;
  ring_inner_m: number;
  ring_outer_m: number;
  zone_share_limit_percent: number;
  zone_not_excluded_cells: number;
  ring_valid_pixels_min: number;
  ring_valid_pixels_median: number;
  zone_pixel_percent: number;
}

export interface EmbeddingModel {
  key: EmbeddingModelKey;
  name: string;
  description: string;
  /** 채택 기준을 적용하는 방법인지. 기준인 지금 방식과 참고로만 싣는 방법은 `false` */
  judged: boolean;
  settings: Readonly<Record<string, unknown>>;
}

export interface EmbeddingCaptured {
  area_percent: number;
  site_percent: number;
  low: number;
  high: number;
}

export interface EmbeddingDifference {
  area_percent: number;
  /** 그 방법에서 지금 방식을 뺀 값(%p) */
  difference: number;
  low: number;
  high: number;
}

export type EmbeddingCapturedByModel = Readonly<Record<EmbeddingModelKey, readonly EmbeddingCaptured[]>>;
export type EmbeddingDifferencesByModel = Readonly<Record<EmbeddingComparedKey, readonly EmbeddingDifference[]>>;

export interface EmbeddingByBuffer {
  buffer_m: number;
  /** 환경 유사도만 모델의 값으로 바꾼 전체 지수 */
  full: EmbeddingCapturedByModel;
  /** 환경 요소만 쓴 점수 */
  environment_only: EmbeddingCapturedByModel;
  differences: { full: EmbeddingDifferencesByModel; environment_only: EmbeddingDifferencesByModel };
}

export interface EmbeddingAdoption {
  rule: string;
  models: readonly { key: "ring"; met: boolean; reasons: readonly string[] }[];
  not_applied: readonly { key: "own"; reason: string }[];
}

export interface EmbeddingResult {
  schema_version: 1;
  created_at: string;
  analysis_id: string;
  model_version: string;
  site_count: number;
  block_count: number;
  block_size_m: number;
  interval_percent: number;
  bootstrap_runs: number;
  seed: number;
  package_versions: Readonly<Record<string, string>>;
  source: EmbeddingSource;
  features: EmbeddingFeatureSummary;
  models: readonly EmbeddingModel[];
  by_buffer: readonly EmbeddingByBuffer[];
  adoption: EmbeddingAdoption;
  /** 화면에 그대로 보일 결과 문장 */
  findings: readonly string[];
  /** 화면에 그대로 보일 주의할 점 */
  caveats: readonly string[];
}

export interface EmbeddingResponse {
  available: boolean;
  result: EmbeddingResult | null;
}

const whole: Check<number> = (value, path) =>
  typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : fail(path);

const version: Check<1> = (value, path) => (value === 1 ? 1 : fail(path));

/** 화면이 링크로 쓰므로 웹 주소만 받는다. */
const webUrl: Check<string> = (value, path) => {
  const written = text(value, path);
  return /^https?:\/\//.test(written) ? written : fail(path);
};

/** 값이 모두 글인 객체. `object`는 정해진 항목만 확인하므로 따로 만든다. */
const textRecord: Check<Readonly<Record<string, string>>> = (value, path) => {
  if (typeof value !== "object" || value === null || Array.isArray(value)) fail(path);
  for (const [key, item] of Object.entries(value as Record<string, unknown>)) text(item, `${path}.${key}`);
  return value as Record<string, string>;
};

const source = object({
  dataset_id: text,
  title: text,
  year: whole,
  license: text,
  attribution: list(text),
  source_url: webUrl,
  resolution_m: whole,
  dimensions: whole,
  file_sha256: text,
});

const features = object({
  cells: whole,
  ring_inner_m: whole,
  ring_outer_m: whole,
  zone_share_limit_percent: whole,
  zone_not_excluded_cells: whole,
  ring_valid_pixels_min: whole,
  ring_valid_pixels_median: num,
  zone_pixel_percent: num,
});

const model = object({
  key: oneOf("current", "ring", "own"),
  name: text,
  description: text,
  judged: flag,
  settings: object({}),
});

const captured = object({ area_percent: whole, site_percent: num, low: num, high: num });
const difference = object({ area_percent: whole, difference: num, low: num, high: num });
const capturedByModel = object({ current: list(captured), ring: list(captured), own: list(captured) });
const differencesByModel = object({ ring: list(difference), own: list(difference) });

const byBuffer = object({
  buffer_m: whole,
  full: capturedByModel,
  environment_only: capturedByModel,
  differences: object({ full: differencesByModel, environment_only: differencesByModel }),
});

const adoption = object({
  rule: text,
  models: oneEach(["ring"], object({ key: oneOf("ring"), met: flag, reasons: list(text) })),
  not_applied: oneEach(["own"], object({ key: oneOf("own"), reason: text })),
});

const result: Check<EmbeddingResult> = object({
  schema_version: version,
  created_at: dateText,
  analysis_id: text,
  model_version: text,
  site_count: whole,
  block_count: whole,
  block_size_m: whole,
  interval_percent: whole,
  bootstrap_runs: whole,
  seed: whole,
  package_versions: textRecord,
  source,
  features,
  models: oneEach(["current", "ring", "own"], model),
  by_buffer: list(byBuffer),
  adoption,
  findings: list(text),
  caveats: list(text),
});

const response = object({ available: flag, result: nullable(result) });

const checkEmbedding: Check<EmbeddingResponse> = (value, path) => {
  const { available, result: found } = response(value, path);
  // `available`과 `result`는 함께 있거나 함께 없다.
  if (available !== (found !== null)) fail(path ? `${path}.result` : "result");
  return value as EmbeddingResponse;
};

const NONE: EmbeddingResponse = { available: false, result: null };

export function getEmbedding(options?: RequestOptions): Promise<EmbeddingResponse> {
  return request({ url: "/api/v1/embedding", check: checkEmbedding, timeoutMs: 20_000, whenMissing: NONE }, options);
}

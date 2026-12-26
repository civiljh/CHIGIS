/**
 * 옛 지도의 자동 위치 맞춤 `GET /api/v1/georef`, `POST /api/v1/georef/fit` (docs/API.md 10장, ADR-0009).
 * 보기 전용이며 위험도·신뢰도·불확실성 계산에는 쓰지 않는다.
 */
import { request, type RequestOptions } from "./client";
import { ApiError } from "./errors";
import { fail, flag, list, nullable, num, object, oneOf, sized, text, type Check } from "./validate";

export const TRANSFORM_IDS = ["corners", "similarity", "affine", "projective", "poly2", "poly3", "tps"] as const;
export type TransformId = (typeof TRANSFORM_IDS)[number];

export const POINT_REASONS = ["weak", "ambiguous", "outlier"] as const;
export type PointReason = (typeof POINT_REASONS)[number];

/** [경도, 위도] */
export type LonLatPair = readonly [lon: number, lat: number];
/** [동, 북] (m) */
export type OffsetPair = readonly [east: number, north: number];
/** 원본 도엽의 화소 [x, y] */
export type PixelPair = readonly [x: number, y: number];

export interface GeorefSettings {
  window_m: number;
  step_m: number;
  search_m: number;
  min_contrast: number;
  min_ratio: number;
  block_px: number;
  exclusion_px: number;
}

export interface GeorefSheet {
  id: string;
  name: string;
  name_ko: string;
  windows: number;
  used: number;
  /** 도곽 네 모서리(지금 방식). 서북부터 시계 방향 */
  outline: readonly LonLatPair[];
}

export interface GeorefPoint {
  id: string;
  sheet: string;
  pixel: PixelPair;
  /** 지금 방식으로 놓인 자리 */
  old: LonLatPair;
  /** 맞춰 찾은 자리 */
  target: LonLatPair;
  contrast: number;
  used: boolean;
  reason: PointReason | null;
  /** 시험판의 교차검증에서 놓인 자리 − `target`. 재지 않았으면 null */
  residual: OffsetPair | null;
}

export interface GeorefStats {
  points: number;
  median_m: number;
  p90_m: number;
  rmse_m: number;
}

export interface GeorefTransform {
  id: TransformId;
  name: string;
  overall: GeorefStats | null;
  sheets: Readonly<Record<string, GeorefStats | null>>;
}

export interface GeorefErrors {
  median_m: number;
  p90_m: number;
  mean_m: number;
}

export interface GeorefCompared {
  points: number;
  blocks: number;
  now: GeorefErrors;
  trial: GeorefErrors;
  /** (시험판 − 지금)의 평균과 90% 범위 */
  change: { mean_m: number; low_m: number; high_m: number };
}

export interface GeorefVerification {
  clear: GeorefCompared;
  all: GeorefCompared;
  better: boolean;
  statement: string;
  note: string | null;
}

export interface GeorefSummit {
  sheet: string;
  printed_m: number;
  old: LonLatPair;
  target: LonLatPair;
  clear: boolean;
  now_m: number;
  trial_m: number;
}

export interface GeorefCell {
  corners: readonly LonLatPair[];
  /** 가까운 기준점이 없으면 null(모름) */
  now_m: number | null;
  trial_m: number | null;
}

export interface GeorefTiles {
  sha256: string;
  size_bytes: number;
  count: number;
  min_zoom: number;
  max_zoom: number;
  tile_size: number;
  bounds: readonly [west: number, south: number, east: number, north: number];
}

export interface GeorefResult {
  schema_version: 1;
  title: string;
  settings: GeorefSettings;
  sheets: readonly GeorefSheet[];
  points: readonly GeorefPoint[];
  transforms: readonly GeorefTransform[];
  trial: { transform: TransformId; name: string };
  verification: GeorefVerification;
  summits: readonly GeorefSummit[];
  error_map: { cell_m: number; unknown_beyond_m: number; cells: readonly GeorefCell[] };
  tiles: GeorefTiles;
  notes: readonly string[];
  attribution: readonly string[];
  license: string;
}

export interface GeorefResponse {
  available: boolean;
  result: GeorefResult | null;
}

export interface FitPoint {
  /** 지금 방식으로 놓인 옛 지도 위의 자리 */
  old: LonLatPair;
  /** 그 자리가 실제로 가야 할 곳 */
  target: LonLatPair;
}

export interface FitRequest {
  sheet: string;
  transform: TransformId;
  points: readonly FitPoint[];
}

export interface FitPointResult {
  pixel: PixelPair;
  /** 고른 변환의 교차검증 어긋남. 건너뛴 블록이거나 맞추지 못하면 null */
  residual: OffsetPair | null;
  fitted: OffsetPair | null;
}

export interface FitTransform {
  id: TransformId;
  name: string;
  usable: boolean;
  reason: string | null;
  cv: GeorefStats | null;
}

export interface FitGridCell {
  from: LonLatPair;
  to: LonLatPair | null;
}

export interface FitResult {
  sheet: string;
  transform: TransformId;
  /** 보낸 차례대로 */
  points: readonly FitPointResult[];
  /** 일곱 개 모두 */
  transforms: readonly FitTransform[];
  best: TransformId | null;
  grid: readonly FitGridCell[];
}

/** 서버가 받는 점의 가장 많은 수 */
export const MAX_FIT_POINTS = 400;

const pair = sized(2, num) as Check<readonly [number, number]>;
const outline = sized(4, pair);
const transformId = oneOf(...TRANSFORM_IDS);

/** `{ 이름: 값 }` 모양. 값마다 `check`로 확인한다. */
function dictionary<T>(check: Check<T>): Check<Readonly<Record<string, T>>> {
  return (value, path) => {
    if (typeof value !== "object" || value === null || Array.isArray(value)) fail(path);
    for (const [key, item] of Object.entries(value)) check(item, path ? `${path}.${key}` : key);
    return value as Readonly<Record<string, T>>;
  };
}

/** 일곱 변환이 하나씩. 순서는 보지 않는다. */
function sevenTransforms<T extends { id: TransformId }>(check: Check<T>): Check<readonly T[]> {
  const items = sized(TRANSFORM_IDS.length, check);
  return (value, path) => {
    const result = items(value, path);
    return new Set(result.map((item) => item.id)).size === result.length ? result : fail(path);
  };
}

const version: Check<1> = (value, path) => (value === 1 ? 1 : fail(path));
const stats = object({ points: num, median_m: num, p90_m: num, rmse_m: num });
const errors = object({ median_m: num, p90_m: num, mean_m: num });
const compared = object({
  points: num,
  blocks: num,
  now: errors,
  trial: errors,
  change: object({ mean_m: num, low_m: num, high_m: num }),
});

const resultShape = object({
  schema_version: version,
  title: text,
  settings: object({
    window_m: num,
    step_m: num,
    search_m: num,
    min_contrast: num,
    min_ratio: num,
    block_px: num,
    exclusion_px: num,
  }),
  sheets: list(object({ id: text, name: text, name_ko: text, windows: num, used: num, outline })),
  points: list(
    object({
      id: text,
      sheet: text,
      pixel: pair,
      old: pair,
      target: pair,
      contrast: num,
      used: flag,
      reason: nullable(oneOf(...POINT_REASONS)),
      residual: nullable(pair),
    }),
  ),
  transforms: sevenTransforms(
    object({ id: transformId, name: text, overall: nullable(stats), sheets: dictionary(nullable(stats)) }),
  ),
  trial: object({ transform: transformId, name: text }),
  verification: object({ clear: compared, all: compared, better: flag, statement: text, note: nullable(text) }),
  summits: list(
    object({ sheet: text, printed_m: num, old: pair, target: pair, clear: flag, now_m: num, trial_m: num }),
  ),
  error_map: object({
    cell_m: num,
    unknown_beyond_m: num,
    cells: list(object({ corners: outline, now_m: nullable(num), trial_m: nullable(num) })),
  }),
  tiles: object({
    sha256: text,
    size_bytes: num,
    count: num,
    min_zoom: num,
    max_zoom: num,
    tile_size: num,
    bounds: sized(4, num),
  }),
  notes: list(text),
  attribution: list(text),
  license: text,
});

/** 기준점과 확인 지점은 도엽 목록에 있는 도엽의 것이어야 한다. 아니면 화면에서 말없이 빠진다. */
const result: Check<GeorefResult> = (value, path) => {
  const document = resultShape(value, path) as unknown as GeorefResult;
  const known = new Set(document.sheets.map((sheet) => sheet.id));
  for (const [name, items] of [
    ["points", document.points],
    ["summits", document.summits],
  ] as const) {
    items.forEach((item, index) => {
      if (!known.has(item.sheet)) fail(`${path}.${name}[${index}].sheet`);
    });
  }
  return document;
};

const response = object({ available: flag, result: nullable(result) });

const checkGeoref: Check<GeorefResponse> = (value, path) => {
  const { available, result: found } = response(value, path);
  // `available`과 `result`는 함께 있거나 함께 없다.
  if (available !== (found !== null)) fail(path ? `${path}.result` : "result");
  return value as GeorefResponse;
};

const NONE: GeorefResponse = { available: false, result: null };

/** 만들지 않은 서버(404)는 `available: false`로 답한다. */
export function getGeoref(options?: RequestOptions): Promise<GeorefResponse> {
  return request({ url: "/api/v1/georef", check: checkGeoref, timeoutMs: 20_000, whenMissing: NONE }, options);
}

/** 보낸 것과 답이 맞는지도 확인한다: 점의 수와 차례로 화면의 점에 답을 붙이기 때문이다. */
function fitCheck(body: FitRequest): Check<FitResult> {
  return object({
    sheet: oneOf(body.sheet),
    transform: oneOf(body.transform),
    points: sized(body.points.length, object({ pixel: pair, residual: nullable(pair), fitted: nullable(pair) })),
    transforms: sevenTransforms(
      object({ id: transformId, name: text, usable: flag, reason: nullable(text), cv: nullable(stats) }),
    ),
    best: nullable(transformId),
    grid: list(object({ from: pair, to: nullable(pair) })),
  }) as unknown as Check<FitResult>;
}

/** 고친 기준점으로 다시 계산한다. 서버는 아무것도 저장하지 않는다. */
export function fitGeoref(body: FitRequest, options?: RequestOptions): Promise<FitResult> {
  return request({ url: "/api/v1/georef/fit", check: fitCheck(body), timeoutMs: 30_000, body }, options);
}

/** 서버가 가리킨 문제 있는 점의 번호(0부터). 그런 오류가 아니면 null */
export function fitErrorPoint(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.kind !== "server") return null;
  const { details } = error;
  if (typeof details !== "object" || details === null || !("point" in details)) return null;
  const { point } = details as { point: unknown };
  return typeof point === "number" && Number.isInteger(point) && point >= 0 ? point : null;
}

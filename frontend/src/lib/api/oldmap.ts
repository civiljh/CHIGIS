/**
 * 옛 지도에서 읽은 땅 쓰임 `GET /api/v1/oldmap` (docs/API.md 10장, ADR-0012).
 * 보기 전용이며 위험도·신뢰도·불확실성 계산에는 쓰지 않는다. 라벨을 AI가 읽었으므로 비율은 정확도가 아니다.
 */
import { request, type RequestOptions } from "./client";
import { fail, flag, list, nullable, num, object, oneOf, sized, text, type Check } from "./validate";

/** 타일의 `k`(0–5)는 `classes[]`의 차례다. 아래는 있어야 하는 ID이며 차례는 응답을 따른다. */
export const CLASS_IDS = ["paddy", "dry", "village", "forest", "waste", "sand"] as const;
export type ClassId = (typeof CLASS_IDS)[number];
/** 타일의 `n`(0–4)은 `covers[]`의 차례다. */
export const COVER_IDS = ["forest", "cropland", "built", "water", "other"] as const;
export type CoverId = (typeof COVER_IDS)[number];
/** 타일의 기호 점 `k`(0–5)는 `symbols[]`의 차례다. */
export const SYMBOL_IDS = ["paddy", "waste", "pine", "conifer", "broadleaf", "trig"] as const;
export type SymbolId = (typeof SYMBOL_IDS)[number];
/** 타일의 `c`. 그대로, 숲이 됨, 시가지가 됨, 농경지가 됨, 그 밖으로 바뀜 */
export const CHANGE_IDS = [0, 1, 2, 3, 4] as const;
export type ChangeId = (typeof CHANGE_IDS)[number];
export type Level3 = 1 | 2 | 3;

/** [값, 90% 범위의 아래 끝, 위 끝] (0–100) */
export type Share = readonly [value: number, low: number, high: number];

export interface OldmapClass {
  id: ClassId;
  name: string;
  /** 지도 범례의 원래 이름과 뜻 */
  legend: string;
  /** 지도에 보인 칸 */
  cells: number;
  few_tests: boolean;
}

export interface OldmapSymbol {
  id: SymbolId;
  name: string;
  count: number;
  shown: boolean;
  labels: number;
  found: number;
  matched: number;
  precision: Share | null;
  recall: Share | null;
}

export interface OldmapAgreement {
  cells: number;
  matched: number;
  share: Share;
  kappa: number;
}

export interface OldmapTest {
  sure: OldmapAgreement;
  known: OldmapAgreement;
  terrain_only: Share;
  most_common: Share;
  unread: number;
  /** 줄은 라벨, 칸은 지도. 차례는 `classes` */
  matrix: readonly (readonly number[])[];
  levels: readonly { level: Level3; name: string; cells: number; matched: number }[];
}

export interface OldmapSample {
  cells: number;
  read: number;
  ambiguous: number;
  old: readonly { class: ClassId; cells: number; share: Share }[];
  now: readonly { class: ClassId; cells: number; to: readonly { cover: CoverId; cells: number; share: Share | null }[] }[];
}

export interface OldmapTiles {
  sha256: string;
  size_bytes: number;
  count: number;
  min_zoom: number;
  max_zoom: number;
  layer: string;
  bounds: readonly [west: number, south: number, east: number, north: number];
}

export interface OldmapResult {
  schema_version: 1;
  created_at: string;
  title: string;
  cell_m: number;
  levels: readonly number[];
  classes: readonly OldmapClass[];
  symbols: readonly OldmapSymbol[];
  test: OldmapTest;
  sample: OldmapSample;
  covers: readonly { id: CoverId; name: string }[];
  changes: readonly { id: ChangeId; name: string; cells: number }[];
  land_tiles: OldmapTiles;
  symbol_tiles: OldmapTiles;
  labels: {
    reader: "ai";
    expert_review: boolean;
    train_cells: number;
    test_cells: number;
    test_windows: number;
    random_cells: number;
  };
  model: { name: string; parameters: number; weights_sha256: string; classifier_sha256: string };
  notes: readonly string[];
  attribution: readonly string[];
  license: string;
}

export interface OldmapResponse {
  available: boolean;
  result: OldmapResult | null;
}

const share = sized(3, num);
const classId = oneOf(...CLASS_IDS);
const coverId = oneOf(...COVER_IDS);

/** 정해진 값 가운데 하나인 수 */
function numberOf<const T extends number>(...values: readonly T[]): Check<T> {
  return (value, path) => (values.includes(value as T) ? (value as T) : fail(path));
}

/** `ids`가 하나씩 모두 있는 목록. 차례는 타일의 번호가 되므로 응답을 그대로 둔다. */
function everyId<T extends { id: string | number }>(ids: readonly (string | number)[], check: Check<T>): Check<readonly T[]> {
  const items = sized(ids.length, check);
  return (value, path) => {
    const result = items(value, path);
    return new Set(result.map((item) => item.id)).size === ids.length ? result : fail(path);
  };
}

const agreement = object({ cells: num, matched: num, share, kappa: num });
const tiles = object({
  sha256: text,
  size_bytes: num,
  count: num,
  min_zoom: num,
  max_zoom: num,
  layer: text,
  bounds: sized(4, num),
});

const resultShape = object({
  schema_version: numberOf(1),
  created_at: text,
  title: text,
  cell_m: num,
  levels: list(num),
  classes: everyId(
    CLASS_IDS,
    object({ id: classId, name: text, legend: text, cells: num, few_tests: flag }),
  ),
  symbols: everyId(
    SYMBOL_IDS,
    object({
      id: oneOf(...SYMBOL_IDS),
      name: text,
      count: num,
      shown: flag,
      labels: num,
      found: num,
      matched: num,
      precision: nullable(share),
      recall: nullable(share),
    }),
  ),
  test: object({
    sure: agreement,
    known: agreement,
    terrain_only: share,
    most_common: share,
    unread: num,
    matrix: sized(CLASS_IDS.length, sized(CLASS_IDS.length, num)),
    levels: sized(3, object({ level: numberOf(1, 2, 3), name: text, cells: num, matched: num })),
  }),
  sample: object({
    cells: num,
    read: num,
    ambiguous: num,
    old: list(object({ class: classId, cells: num, share })),
    now: list(
      object({
        class: classId,
        cells: num,
        to: list(object({ cover: coverId, cells: num, share: nullable(share) })),
      }),
    ),
  }),
  covers: everyId(COVER_IDS, object({ id: coverId, name: text })),
  changes: everyId(CHANGE_IDS, object({ id: numberOf(...CHANGE_IDS), name: text, cells: num })),
  land_tiles: tiles,
  symbol_tiles: tiles,
  labels: object({
    reader: oneOf("ai"),
    expert_review: flag,
    train_cells: num,
    test_cells: num,
    test_windows: num,
    random_cells: num,
  }),
  model: object({ name: text, parameters: num, weights_sha256: text, classifier_sha256: text }),
  notes: list(text),
  attribution: list(text),
  license: text,
});

const response = object({ available: flag, result: nullable(resultShape) });

const checkOldmap: Check<OldmapResponse> = (value, path) => {
  const { available, result } = response(value, path);
  // `available`과 `result`는 함께 있거나 함께 없다.
  if (available !== (result !== null)) fail(path ? `${path}.result` : "result");
  return value as OldmapResponse;
};

const NONE: OldmapResponse = { available: false, result: null };

/** 만들지 않은 서버(404)는 `available: false`로 답한다. */
export function getOldmap(options?: RequestOptions): Promise<OldmapResponse> {
  return request({ url: "/api/v1/oldmap", check: checkOldmap, timeoutMs: 20_000, whenMissing: NONE }, options);
}

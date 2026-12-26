/**
 * 시험용 위치 맞춤 결과(단위 시험과 E2E). 모두 지어낸 값이며 실제 도엽, 기준점, 유산과 상관이 없다.
 */
import type {
  FitRequest,
  FitResult,
  GeorefPoint,
  GeorefResult,
  GeorefSheet,
  GeorefTransform,
  LonLatPair,
  OffsetPair,
  PointReason,
  TransformId,
} from "@/lib/api/georef";
import { TRANSFORM_IDS } from "@/lib/api/georef";
import { moveBy } from "./geo";

const round = (value: number): number => Math.round(value * 1e7) / 1e7;
const shifted = (point: LonLatPair, offset: OffsetPair): LonLatPair => {
  const [lon, lat] = moveBy(point, offset);
  return [round(lon), round(lat)];
};

export const TRANSFORM_NAMES: Readonly<Record<TransformId, string>> = {
  corners: "지금 방식(네 모서리)",
  similarity: "닮음",
  affine: "아핀",
  projective: "투영",
  poly2: "2차 다항식",
  poly3: "3차 다항식",
  tps: "얇은 판 스플라인",
};

export const SHEET_IDS = ["test-sheet-1", "test-sheet-2", "test-sheet-3", "test-sheet-4"] as const;

const corner = (west: number, north: number): readonly LonLatPair[] => [
  [west, north],
  [round(west + 0.25), north],
  [round(west + 0.25), round(north - 0.1667)],
  [west, round(north - 0.1667)],
];

const SHEETS: readonly GeorefSheet[] = (
  [
    ["test-sheet-1", "試驗一", "시험 도엽 1", 129.0, 36.0],
    ["test-sheet-2", "試驗二", "시험 도엽 2", 129.25, 36.0],
    ["test-sheet-3", "試驗三", "시험 도엽 3", 129.0, 35.8333],
    ["test-sheet-4", "試驗四", "시험 도엽 4", 129.25, 35.8333],
  ] as const
).map(([id, name, name_ko, west, north]) => ({
  id,
  name,
  name_ko,
  windows: 6,
  used: 4,
  outline: corner(west, north),
}));

interface PointSpec {
  target: LonLatPair;
  /** 지금 방식의 어긋남(old − target) */
  now: OffsetPair;
  residual: OffsetPair | null;
  reason: PointReason | null;
}

const SPECS: readonly PointSpec[] = [
  { target: [129.1, 35.92], now: [30, 40], residual: [6, -8], reason: null },
  { target: [129.13, 35.92], now: [-20, 0], residual: [-5, 0], reason: null },
  { target: [129.1, 35.89], now: [0, -25], residual: [0, 4], reason: null },
  { target: [129.13, 35.89], now: [12, 5], residual: [3, 3], reason: null },
  { target: [129.16, 35.92], now: [70, 10], residual: null, reason: "weak" },
  { target: [129.16, 35.89], now: [-8, 60], residual: null, reason: "ambiguous" },
];

/** 도엽 `sheet`(1–4)의 점. 도엽마다 같은 모양을 조금씩 옮긴다. */
function pointsOf(sheetNumber: number): readonly GeorefPoint[] {
  const sheet = SHEET_IDS[sheetNumber - 1]!;
  const [west, north] = SHEETS[sheetNumber - 1]!.outline[0]!;
  const delta: LonLatPair = [round(west - 129.0), round(north - 36.0)];
  return SPECS.map((spec, index) => {
    const target: LonLatPair = [round(spec.target[0] + delta[0]), round(spec.target[1] + delta[1])];
    const reason = sheetNumber === 2 && index === 3 ? "outlier" : spec.reason;
    return {
      id: `${sheetNumber}-01-0${index + 1}`,
      sheet,
      pixel: [1000.5 + index * 400, 800.5 + index * 300],
      old: shifted(target, spec.now),
      target,
      contrast: 9.5,
      used: reason === null,
      reason,
      residual: reason === null ? spec.residual : null,
    };
  });
}

const statsOf = (median_m: number) => ({ points: 16, median_m, p90_m: median_m * 2, rmse_m: median_m * 1.2 });

const TRANSFORM_MEDIANS: Readonly<Record<TransformId, number>> = {
  corners: 28.8,
  similarity: 26.5,
  affine: 18.9,
  projective: 19,
  poly2: 17.1,
  poly3: 18.8,
  tps: 16.3,
};

function transforms(): readonly GeorefTransform[] {
  return TRANSFORM_IDS.map((id) => ({
    id,
    name: TRANSFORM_NAMES[id],
    overall: statsOf(TRANSFORM_MEDIANS[id]),
    sheets: Object.fromEntries(
      SHEET_IDS.map((sheet, at) => [sheet, id === "poly3" && at === 3 ? null : statsOf(TRANSFORM_MEDIANS[id] + at)]),
    ),
  }));
}

const errors = (median_m: number, p90_m: number, mean_m: number) => ({ median_m, p90_m, mean_m });

export function makeGeorefResult(overrides: Partial<GeorefResult> = {}): GeorefResult {
  return {
    schema_version: 1,
    title: "옛 지도 자동 위치 맞춤 (시험판)",
    settings: {
      window_m: 2457.6,
      step_m: 1280,
      search_m: 307.2,
      min_contrast: 5,
      min_ratio: 1.2,
      block_px: 1600,
      exclusion_px: 800,
    },
    sheets: SHEETS,
    points: [1, 2, 3, 4].flatMap(pointsOf),
    transforms: transforms(),
    trial: { transform: "tps", name: TRANSFORM_NAMES.tps },
    verification: {
      clear: {
        points: 5,
        blocks: 4,
        now: errors(29.1, 156.1, 55.5),
        trial: errors(17.7, 167.4, 47.9),
        change: { mean_m: -7.6, low_m: -12.1, high_m: -2.6 },
      },
      all: {
        points: 9,
        blocks: 6,
        now: errors(45.5, 164.3, 64.9),
        trial: errors(25.5, 167.3, 59.3),
        change: { mean_m: -5.7, low_m: -9.6, high_m: -1.6 },
      },
      better: true,
      statement: "시험용 판정 문장입니다. 시험판이 지금보다 정확하다고 말할 수 있습니다.",
      note: null,
    },
    summits: [
      { sheet: SHEET_IDS[0], printed_m: 295.4, old: [129.105, 35.905], target: [129.1062, 35.9049], clear: true, now_m: 45.5, trial_m: 8.2 },
      { sheet: SHEET_IDS[0], printed_m: 410, old: [129.115, 35.905], target: [129.1162, 35.905], clear: false, now_m: 120, trial_m: 125 },
      { sheet: SHEET_IDS[1], printed_m: 172, old: [129.3, 35.9], target: [129.3001, 35.9001], clear: true, now_m: 12, trial_m: 33 },
    ],
    error_map: {
      cell_m: 1000,
      unknown_beyond_m: 2000,
      cells: [
        cellAt(129.08, 35.93, 28, 3),
        cellAt(129.091, 35.93, 45, 12),
        cellAt(129.102, 35.93, null, null),
        cellAt(129.113, 35.93, 19, 9),
      ],
    },
    tiles: {
      sha256: "a".repeat(64),
      size_bytes: 1000,
      count: 10,
      min_zoom: 9,
      max_zoom: 14,
      tile_size: 512,
      bounds: [129.0, 35.6666, 129.5, 36.0],
    },
    notes: ["시험용 한계 문장 1입니다.", "시험용 한계 문장 2입니다."],
    attribution: ["시험 도서관 (원자료: 시험 측량부)"],
    license: "Public Domain Mark 1.0",
    ...overrides,
  };
}

/** 가장자리가 1km쯤인 칸 */
function cellAt(west: number, north: number, now_m: number | null, trial_m: number | null) {
  return {
    corners: [
      [west, north],
      [round(west + 0.011), north],
      [round(west + 0.011), round(north - 0.009)],
      [west, round(north - 0.009)],
    ] as readonly LonLatPair[],
    now_m,
    trial_m,
  };
}

/** 시험용 서버의 `POST /fit`: 점의 수를 그대로 답에 쓴다. 값은 지어낸 것이다. */
export function makeFitResult(body: FitRequest, overrides: Partial<FitResult> = {}): FitResult {
  const count = body.points.length;
  return {
    sheet: body.sheet,
    transform: body.transform,
    points: body.points.map((_, at) => ({
      pixel: [2000 + at * 10, 1500 + at * 10],
      residual: at % 7 === 6 ? null : [10, -15],
      fitted: [1, 1],
    })),
    transforms: TRANSFORM_IDS.map((id) => {
      const usable = !(id === "poly3" && count < 20);
      return {
        id,
        name: TRANSFORM_NAMES[id],
        usable,
        reason: usable ? null : `기준점이 20곳 이상 필요합니다(지금 ${count}곳).`,
        cv: usable && id !== "projective" ? { points: count, median_m: TRANSFORM_MEDIANS[id] + 100 - count, p90_m: 90, rmse_m: 50 } : null,
      };
    }),
    best: "tps",
    grid: [
      { from: [129.1, 35.91], to: [129.1003, 35.9101] },
      { from: [129.14, 35.91], to: [129.1402, 35.9098] },
      { from: [129.2, 35.85], to: null },
    ],
    ...overrides,
  };
}

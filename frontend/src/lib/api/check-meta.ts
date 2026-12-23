/** `GET /api/v1/meta`의 형식(docs/API.md 3장) */
import { HERITAGE_TYPE_KEYS, analysisInfo, bounds, heritageTypeKey } from "./check-common";
import type { LevelClass, Meta, ModelComparison, Validation } from "./types";
import {
  dateText,
  fail,
  fiveLevels,
  flag,
  level,
  list,
  nullable,
  num,
  object,
  oneEach,
  oneOf,
  sized,
  text,
  type Check,
} from "./validate";

const METRIC_KEYS = ["risk", "confidence", "uncertainty"] as const;

const levelClass = object({ level, label: text, min: num, max: num });

/** 등급 구간은 0에서 시작해 빈틈없이 100까지 이어진다. */
const levelClasses: Check<readonly LevelClass[]> = (value, path) => {
  const classes = fiveLevels(levelClass)(value, path);
  let end = 0;
  classes.forEach((item, index) => {
    if (item.min !== end) fail(`${path}[${index}].min`);
    if (item.max <= item.min) fail(`${path}[${index}].max`);
    end = item.max;
  });
  if (end !== 100) fail(`${path}[4].max`);
  return classes;
};

const metric = object({ key: oneOf(...METRIC_KEYS), name: text, description: text, classes: levelClasses });

const heritageType = object({
  key: heritageTypeKey,
  name: text,
  site_count: num,
  weight: num,
  components: list(oneOf("environment", "proximity", "rule")),
  small_sample: flag,
});

/** 비율을 셀 유산이 없으면 세 값이, 무작위 비교는 `low`와 `high`가 `null`이다. */
const captured = object({ area_percent: num, site_percent: nullable(num), low: nullable(num), high: nullable(num) });
const fourCaptured = sized(4, captured);
const laterResults = { full: list(captured), proximity_only: list(captured), environment_only: list(captured) };

const validation: Check<Validation> = object({
  method: text,
  site_count: num,
  block_count: num,
  buffer_m: num,
  interval_percent: num,
  captured: fourCaptured,
  comparisons: list(object({ key: text, name: text, captured: list(captured) })),
  by_distance: sized(
    5,
    object({ buffer_m: num, full: fourCaptured, proximity_only: fourCaptured, environment_only: fourCaptured }),
  ),
  by_year: sized(
    4,
    object({
      known_until: num,
      known_count: num,
      later: object({ site_count: num, ...laterResults }),
      later_apart: object({ min_distance_m: num, site_count: num, ...laterResults }),
    }),
  ),
  findings: list(text),
  caveats: list(text),
});

const COMPARED_MODEL_KEYS = ["random_forest", "xgboost", "ensemble"] as const;
const COMPARISON_MODEL_KEYS = ["current", ...COMPARED_MODEL_KEYS] as const;

const capturedByModel = object({
  current: list(captured),
  random_forest: list(captured),
  xgboost: list(captured),
  ensemble: list(captured),
});
const difference = object({ area_percent: num, difference: num, low: num, high: num });
const differencesByModel = object({
  random_forest: list(difference),
  xgboost: list(difference),
  ensemble: list(difference),
});

const modelComparison: Check<ModelComparison> = object({
  analysis_id: text,
  created_at: dateText,
  site_count: num,
  block_count: num,
  interval_percent: num,
  bootstrap_runs: num,
  seed: num,
  // 모델 설정은 화면에서 읽지 않으므로 객체인지만 본다.
  models: oneEach(
    COMPARISON_MODEL_KEYS,
    object({ key: oneOf(...COMPARISON_MODEL_KEYS), name: text, settings: object({}) }),
  ),
  by_buffer: list(
    object({
      buffer_m: num,
      full: capturedByModel,
      environment_only: capturedByModel,
      differences: object({ full: differencesByModel, environment_only: differencesByModel }),
    }),
  ),
  adoption: object({
    rule: text,
    models: oneEach(COMPARED_MODEL_KEYS, object({ key: oneOf(...COMPARED_MODEL_KEYS), met: flag, reasons: list(text) })),
  }),
  findings: list(text),
  caveats: list(text),
});

const layer = object({ url: text });

export const checkMeta: Check<Meta> = object({
  analysis: analysisInfo,
  study_area: object({ name: text, bounds, land_area_m2: num }),
  grid: object({ cell_size_m: num, crs: text, cell_count: num }),
  layers: object({
    grid: object({ url: text, min_zoom: num, max_zoom: num }),
    boundary: layer,
    excluded: layer,
    waterways: layer,
    heritage: layer,
    heritage_points: layer,
  }),
  metrics: oneEach(METRIC_KEYS, metric),
  heritage_types: oneEach(HERITAGE_TYPE_KEYS, heritageType),
  validation: nullable(validation),
  limitations: list(text),
  sources: list(object({ dataset_id: text, title: text, attribution: list(text), retrieved_at: nullable(dateText) })),
  missing_inputs: list(object({ key: text, name: text, reason: text })),
  model_comparison: nullable(modelComparison),
});

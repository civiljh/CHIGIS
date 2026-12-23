/** 격자 상세의 형식(docs/API.md 4장) */
import {
  HERITAGE_TYPE_KEYS,
  analysisInfo,
  heritageRef,
  heritageTypeKey,
  lonLat,
  nearbyHeritage,
  warning,
} from "./check-common";
import type { CellComponent, CellDetail } from "./types";
import {
  flag,
  level,
  list,
  nullable,
  num,
  object,
  oneEach,
  oneOf,
  score,
  sized,
  text,
  type Check,
} from "./validate";

const levelValue = { score, level, label: text };

const factor = object({
  feature: text,
  name: text,
  value: num,
  unit: text,
  range_min: nullable(num),
  range_max: nullable(num),
  site_percent: nullable(num),
  area_percent: nullable(num),
});

const environmentComponent = object({ key: oneOf("environment"), name: text, score, factors: list(factor) });

const proximityComponent = object({ key: oneOf("proximity"), name: text, score, nearest_site_m: num, decay_m: num });

const ruleComponent = object({
  key: oneOf("rule"),
  name: text,
  score,
  grades: list(object({ feature: text, name: text, value: num, unit: text, grade: level })),
  source: object({ title: text, url: text }),
});

const componentKind = object({ key: oneOf("environment", "proximity", "rule") });

const component: Check<CellComponent> = (value, path) => {
  const { key } = componentKind(value, path);
  if (key === "environment") return environmentComponent(value, path);
  return key === "proximity" ? proximityComponent(value, path) : ruleComponent(value, path);
};

const cellType = object({
  key: heritageTypeKey,
  name: text,
  ...levelValue,
  site_count: num,
  small_sample: flag,
  components: list(component),
});

const deduction = object({ key: text, label: text, points: num, scope: oneOf("city", "cell") });

const position = sized(2, num) as Check<readonly [number, number]>;

export const checkCell: Check<CellDetail> = object({
  cell_id: text,
  analysis: analysisInfo,
  center: lonLat,
  polygon: object({ type: oneOf("Polygon"), coordinates: list(list(position)) }),
  risk: object({ ...levelValue, dominant_type: heritageTypeKey }),
  environment: object(levelValue),
  confidence: object({ ...levelValue, deductions: sized(6, deduction) }),
  uncertainty: object(levelValue),
  types: oneEach(HERITAGE_TYPE_KEYS, cellType),
  terrain: list(object({ key: text, name: text, value: num, unit: text, source_id: text })),
  missing_inputs: list(object({ key: text, name: text })),
  heritage: object({ overlaps: list(heritageRef), nearest: nullable(nearbyHeritage) }),
  warnings: list(warning),
  limitations: list(text),
  source_ids: list(text),
});

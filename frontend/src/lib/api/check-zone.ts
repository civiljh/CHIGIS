/** 구역 분석 결과의 형식(docs/API.md 6장) */
import {
  HERITAGE_TYPE_KEYS,
  analysisInfo,
  bounds,
  heritageShape,
  heritageTypeKey,
  lonLat,
  nearbyHeritage,
  warning,
} from "./check-common";
import type { ZoneAnalysis, ZoneTerrain } from "./types";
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
  score,
  sized,
  text,
  type Check,
} from "./validate";

const TERRAIN_KEYS = ["elevation_m", "slope_deg", "dist_water_m"] as const;

const classShares = fiveLevels(object({ level, label: text, area_m2: num, percent: num }));

const riskSummary = object({ mean: score, max: score, max_cell_id: text, classes: classShares });
const environmentSummary = object({ mean: score, max: score, classes: classShares });
const typeSummaries = oneEach(
  HERITAGE_TYPE_KEYS,
  object({ key: heritageTypeKey, name: text, mean: score, max: score, classes: classShares }),
);
const confidenceSummary = object({ mean: score, min: score, classes: classShares });
const uncertaintySummary = object({ mean: score, max: score, classes: classShares });

export const zonePart = object({
  area_m2: num,
  risk: riskSummary,
  environment: environmentSummary,
  types: typeSummaries,
  confidence: confidenceSummary,
  uncertainty: uncertaintySummary,
});

/** 둘레에 분석할 육지가 없으면 지표 다섯 개가 `null`이다. */
export const surroundings = object({
  buffer_m: num,
  area_m2: num,
  risk: nullable(riskSummary),
  environment: nullable(environmentSummary),
  types: nullable(typeSummaries),
  confidence: nullable(confidenceSummary),
  uncertainty: nullable(uncertaintySummary),
});

const terrainItems = sized(3, object({ key: text, name: text, unit: text, mean: num, min: num, max: num }));

/** 표고, 경사, 하천까지 거리 순서 */
export const terrain: Check<readonly ZoneTerrain[]> = (value, path) => {
  const items = terrainItems(value, path);
  items.forEach((item, index) => {
    if (item.key !== TERRAIN_KEYS[index]) fail(`${path}[${index}].key`);
  });
  return items;
};

export const impact = object({
  conditions: object({
    development_type: oneOf("housing", "commercial", "industrial", "road", "public", "energy", "other"),
    building_area_m2: nullable(num),
    infrastructure_area_m2: nullable(num),
    floors_above: nullable(num),
    floors_below: nullable(num),
    excavation_depth_m: nullable(num),
  }),
  excavation_area_m2: num,
  excavation_area_assumed: flag,
  excavation_volume_m3: nullable(num),
  high_risk_area_m2: num,
  excavation_in_high_risk_m2: object({ min: num, max: num }),
  avoidable_by_layout: nullable(flag),
});

export const zoneCheck = object({
  key: text,
  status: oneOf("may_apply", "not_indicated", "unknown"),
  title: text,
  detail: text,
  laws: list(object({ title: text, url: text })),
});

export const checkZoneAnalysis: Check<ZoneAnalysis> = object({
  analysis: analysisInfo,
  analyzed_at: dateText,
  zone: object({
    name: text,
    area_m2: num,
    perimeter_m: num,
    center: lonLat,
    bounds,
    analyzed_area_m2: num,
    excluded_area_m2: num,
    outside_area_m2: num,
    cell_count: num,
  }),
  inside: zonePart,
  surroundings,
  heritage: object({
    overlaps: list(object({ ...heritageShape, overlap_area_m2: num })),
    nearby: list(nearbyHeritage),
    nearest: nullable(nearbyHeritage),
  }),
  terrain,
  impact,
  checks: list(zoneCheck),
  recommendation: object({ key: text, text, notes: list(text) }),
  warnings: list(warning),
  limitations: list(text),
  law_checked_on: dateText,
  source_ids: list(text),
});

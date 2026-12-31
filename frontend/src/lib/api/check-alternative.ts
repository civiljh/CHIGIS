/** 개발 대안 분석 결과의 형식(docs/API.md, ADR-0019). 구역 분석과 같은 모양의 부분은 그 검사를 그대로 쓴다. */
import { analysisInfo, bounds, heritageShape, lonLat, nearbyHeritage, warning } from "./check-common";
import { impact, surroundings, terrain, zoneCheck, zonePart } from "./check-zone";
import type { AlternativeAnalysis } from "./types";
import { dateText, fail, flag, list, nullable, num, object, text, type Check } from "./validate";

const alternative = object({
  name: text,
  zone_count: num,
  area_m2: num,
  sum_area_m2: num,
  overlap_area_m2: num,
  perimeter_m: num,
  center: lonLat,
  bounds,
  analyzed_area_m2: num,
  excluded_area_m2: num,
  outside_area_m2: num,
  cell_count: num,
});

const alternativeImpact = object({
  excavation_area_m2: num,
  zones_assumed: num,
  excavation_volume_m3: nullable(num),
  zones_without_depth: num,
  high_risk_area_m2: num,
  excavation_in_high_risk_m2: object({ min: num, max: num }),
  avoidable_by_layout: nullable(flag),
});

const opinion = object({ key: text, text, zone_indexes: list(num) });

const zoneSummary = object({
  index: num,
  name: text,
  area_m2: num,
  analyzed_area_m2: num,
  risk_mean: num,
  risk_max: num,
  high_risk_percent: num,
  confidence_mean: num,
  uncertainty_mean: num,
  heritage_overlap_count: num,
  recommendation: object({ key: text, text, notes: list(text) }),
  impact,
  warnings: list(warning),
});

const shape: Check<AlternativeAnalysis> = object({
  analysis: analysisInfo,
  analyzed_at: dateText,
  alternative,
  inside: zonePart,
  surroundings,
  heritage: object({
    overlaps: list(object({ ...heritageShape, overlap_area_m2: num })),
    nearby: list(nearbyHeritage),
    nearest: nullable(nearbyHeritage),
  }),
  terrain,
  impact: alternativeImpact,
  opinion,
  checks: list(zoneCheck),
  zones: list(zoneSummary),
  warnings: list(warning),
  limitations: list(text),
  law_checked_on: dateText,
  source_ids: list(text),
});

/**
 * 화면은 구역의 번호로 이름을 찾으므로, 구역 목록이 0번부터 차례대로이고 `zone_count`와 개수가 같으며
 * 의견의 번호가 그 안에 있는지까지 본다.
 */
export const checkAlternativeAnalysis: Check<AlternativeAnalysis> = (value, path) => {
  const result = shape(value, path);
  const at = (part: string) => (path ? `${path}.${part}` : part);
  const count = result.zones.length;
  if (count === 0 || count !== result.alternative.zone_count) fail(at("zones"));
  result.zones.forEach((zone, position) => {
    if (zone.index !== position) fail(at(`zones[${position}].index`));
  });
  result.opinion.zone_indexes.forEach((index, position) => {
    if (!Number.isInteger(index) || index < 0 || index >= count) fail(at(`opinion.zone_indexes[${position}]`));
  });
  return result;
};

/** 분석 응답에서 표에 필요한 것만 남긴다. 글은 모르는 열쇠에 대비한 서버의 글만 함께 담는다. */
import type { AlternativeAnalysis, ClassShare } from "@/lib/api";
import type { Language } from "@/lib/i18n/language";
import type { Digest, LevelShare } from "./model";

/** 서버는 등급 1–5를 차례로 준다(응답 검사가 확인한다). */
const sharesOf = (classes: readonly ClassShare[]): LevelShare[] =>
  classes.map(({ area_m2, percent }) => ({ area: area_m2, percent }));

export function digestOf(response: AlternativeAnalysis, language: Language): Digest {
  const { analysis, alternative, inside, heritage, impact } = response;
  return {
    analysisId: analysis.analysis_id,
    dataStatus: analysis.data_status,
    analyzedAt: response.analyzed_at,
    lawCheckedOn: response.law_checked_on,
    sourceIds: [...response.source_ids],
    language,
    zoneCount: alternative.zone_count,
    area: alternative.area_m2,
    sumArea: alternative.sum_area_m2,
    overlapArea: alternative.overlap_area_m2,
    analyzedArea: alternative.analyzed_area_m2,
    excludedArea: alternative.excluded_area_m2,
    outsideArea: alternative.outside_area_m2,
    risk: { shares: sharesOf(inside.risk.classes), mean: inside.risk.mean, max: inside.risk.max },
    confidence: { shares: sharesOf(inside.confidence.classes), mean: inside.confidence.mean, min: inside.confidence.min },
    uncertainty: {
      shares: sharesOf(inside.uncertainty.classes),
      mean: inside.uncertainty.mean,
      max: inside.uncertainty.max,
    },
    types: inside.types.map(({ key, name, mean, max }) => ({ key, name, mean, max })),
    heritage: {
      // 영어 응답은 `name`이 영어이고 `name_ko`가 한국어다.
      overlaps: heritage.overlaps.map(({ code, name, name_ko, zone }) => ({ code, name: name_ko ?? name, zone })),
      nearby: heritage.nearby.length,
      nearest: heritage.nearest?.distance_m ?? null,
    },
    impact: {
      excavationArea: impact.excavation_area_m2,
      zonesAssumed: impact.zones_assumed,
      volume: impact.excavation_volume_m3,
      zonesWithoutDepth: impact.zones_without_depth,
      highRiskArea: impact.high_risk_area_m2,
      overlapMin: impact.excavation_in_high_risk_m2.min,
      overlapMax: impact.excavation_in_high_risk_m2.max,
    },
    zoneHighShares: response.zones.map((zone) => zone.high_risk_percent),
    checks: response.checks.map(({ key, status, title }) => ({ key, status, title })),
    opinion: {
      key: response.opinion.key,
      text: response.opinion.text,
      zoneIndexes: [...response.opinion.zone_indexes],
    },
    warnings: response.warnings.map(({ code, message }) => ({ code, message })),
  };
}

/**
 * 보고서에 들어갈 값과 문장을 만드는 순수 함수. 화면은 결과를 그리기만 한다.
 * 수치 표기는 구역 화면, 검증 안내와 같은 함수를 써서 같은 값이 같게 보이게 한다.
 */
import type {
  Captured,
  ClassShare,
  DataStatus,
  HeritageRef,
  Meta,
  MetricKey,
  SourceInfo,
  TypeSummary,
  Validation,
  ZoneAnalysis,
  ZoneConditions,
  ZoneImpact,
  ZonePart,
  ZoneSurroundings,
} from "@/lib/api";
import { bufferText } from "@/lib/cell-evidence/format";
import { DISTANCE_AREA_PERCENT, distanceRows, intervalText, methodSentences } from "@/lib/cell-evidence/validation";
import { formatCoordinate } from "@/lib/coords";
import {
  formatArea,
  formatCount,
  formatDate,
  formatDateTime,
  formatDistance,
  formatPercent,
  formatScore,
} from "@/lib/format";
import { analyzedShare } from "@/lib/zone/analyzed-share";
import { DATA_STATUS_LABELS, DEVELOPMENT_TYPE_LABELS, ZONE_KIND_LABELS } from "@/lib/zone/messages";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { reportMessages as messages } from "./messages";

export type Row = readonly [label: string, value: string];

/** 알려진 유산이 가까이 없을 때의 결과를 보이는 거리 */
const FAR_BUFFER_M = 5000;

const koreaDay = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

const upToTwoDecimals = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });

/** "2026-12-22" (한국 시간) */
export function koreaDateStamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) throw new RangeError("날짜 형식이 올바르지 않습니다.");
  const parts = Object.fromEntries(koreaDay.formatToParts(date).map((part) => [part.type, part.value]));
  return `${parts["year"]}-${parts["month"]}-${parts["day"]}`;
}

/** 저장한 PDF의 기본 파일 이름이 되고 방문 기록에도 남으므로 구역 이름과 위치를 넣지 않는다. */
export function documentTitle(createdAt: string): string {
  return `${messages.documentName} ${koreaDateStamp(createdAt)}`;
}

/** 인쇄할 때 쪽마다 나오는 줄 */
export function runningLine(status: DataStatus): string {
  const parts: string[] = [messages.documentName, messages.notLegal];
  if (status !== "real") parts.push(DATA_STATUS_LABELS[status]);
  return parts.join(" · ");
}

export function isPreviousAnalysis(analysis: ZoneAnalysis, meta: Meta): boolean {
  return analysis.analysis.analysis_id !== meta.analysis.analysis_id;
}

/** 이름은 분석할 때가 아니라 지금의 이름이다. */
export function targetRows({ zone: { name }, analysis }: ZoneReportInput): Row[] {
  const { zone } = analysis;
  const words = messages.target;
  const area = (value: number) => (value > 0 ? formatArea(value) : words.none);
  return [
    [words.name, name],
    [words.center, words.centerValue(formatCoordinate(zone.center.lon), formatCoordinate(zone.center.lat))],
    [words.area, formatArea(zone.area_m2)],
    [words.perimeter, formatDistance(zone.perimeter_m)],
    [words.analyzedArea, formatArea(zone.analyzed_area_m2)],
    [words.analyzedPercent, analyzedShare(zone).percent],
    [words.water, area(zone.excluded_area_m2)],
    [words.outside, area(zone.outside_area_m2)],
  ];
}

export function opinionView({ zone, recommendation }: ZoneAnalysis) {
  const share = analyzedShare(zone);
  return {
    heading: share.heading ?? messages.recommendation.title,
    shareSentence: share.sentence,
    text: recommendation.text,
    notes: recommendation.notes,
  };
}

export function classRows(shares: readonly ClassShare[]) {
  return shares.map(({ level, label, area_m2, percent }) => ({
    level,
    label,
    area: formatArea(area_m2),
    percent: formatPercent(percent),
  }));
}

/** 구역 안의 세 지표. 합치지 않고 따로 보인다. */
export function metricViews({ risk, environment, confidence, uncertainty }: ZonePart) {
  const { risk: riskWords, confidence: confidenceWords, uncertainty: uncertaintyWords } = messages;
  const row = (label: string, score: number): Row => [label, formatScore(score)];
  return [
    {
      metric: "risk" as const,
      heading: riskWords.heading,
      hint: riskWords.hint,
      barLabel: riskWords.bar,
      shares: risk.classes,
      rows: [row(riskWords.mean, risk.mean), row(riskWords.highest, risk.max)],
      environment: riskWords.environment(formatScore(environment.mean), formatScore(environment.max)),
    },
    {
      metric: "confidence" as const,
      heading: confidenceWords.heading,
      hint: confidenceWords.hint,
      barLabel: confidenceWords.bar,
      shares: confidence.classes,
      rows: [row(riskWords.mean, confidence.mean), row(confidenceWords.lowest, confidence.min)],
      environment: null,
    },
    {
      metric: "uncertainty" as const,
      heading: uncertaintyWords.heading,
      hint: uncertaintyWords.hint,
      barLabel: uncertaintyWords.bar,
      shares: uncertainty.classes,
      rows: [row(riskWords.mean, uncertainty.mean), row(uncertaintyWords.highest, uncertainty.max)],
      environment: null,
    },
  ];
}

export function comparisonView(inside: ZonePart, surroundings: ZoneSurroundings) {
  const words = messages.surroundings;
  const distance = formatDistance(surroundings.buffer_m);
  const heading = words.heading(distance);
  const around = words.around(distance);
  const { risk, environment, confidence, uncertainty } = surroundings;
  if (!risk || !environment || !confidence || !uncertainty) return { heading, around, data: null };

  const row = (label: string, a: number, b: number) => [label, formatScore(a), formatScore(b)] as const;
  const bar = (
    metric: MetricKey,
    label: (where: string) => string,
    insideShares: readonly ClassShare[],
    aroundShares: readonly ClassShare[],
  ) => ({
    metric,
    inside: { label: label(words.inside), shares: insideShares },
    around: { label: label(around), shares: aroundShares },
  });
  return {
    heading,
    around,
    data: {
      area: formatArea(surroundings.area_m2),
      bars: [
        bar("risk", words.riskBar, inside.risk.classes, risk.classes),
        bar("confidence", words.confidenceBar, inside.confidence.classes, confidence.classes),
        bar("uncertainty", words.uncertaintyBar, inside.uncertainty.classes, uncertainty.classes),
      ],
      rows: [
        row(words.riskMean, inside.risk.mean, risk.mean),
        row(words.riskMax, inside.risk.max, risk.max),
        row(words.environmentMean, inside.environment.mean, environment.mean),
        row(words.confidenceMean, inside.confidence.mean, confidence.mean),
        row(words.confidenceMin, inside.confidence.min, confidence.min),
        row(words.uncertaintyMean, inside.uncertainty.mean, uncertainty.mean),
        row(words.uncertaintyMax, inside.uncertainty.max, uncertainty.max),
      ],
    },
  };
}

export function typeRows(types: readonly TypeSummary[]) {
  return types.map((type) => [type.name, formatScore(type.mean), formatScore(type.max)] as const);
}

export interface HeritageEntry {
  key: string;
  name: string;
  facts: string;
  measure: string;
}

export function heritageView({ heritage, inside, surroundings }: ZoneAnalysis) {
  const words = messages.heritage;
  const entry = (item: HeritageRef, measure: string): HeritageEntry => ({
    key: `${item.code}-${item.zone}`,
    name: item.name,
    facts: [
      item.designation,
      ZONE_KIND_LABELS[item.zone],
      inside.types.find((type) => type.key === item.type)?.name,
      item.era ?? words.noEra,
    ]
      .filter(Boolean)
      .join(" · "),
    measure,
  });
  const distance = (meters: number) => (meters === 0 ? words.touching : formatDistance(meters));
  return {
    distance: formatDistance(surroundings.buffer_m),
    overlaps: heritage.overlaps.map((item) =>
      entry(item, `${words.overlapArea} ${formatArea(item.overlap_area_m2)}`),
    ),
    nearby: [...heritage.nearby]
      .sort((a, b) => a.distance_m - b.distance_m)
      .map((item) => entry(item, distance(item.distance_m))),
    nearest: heritage.nearest && entry(heritage.nearest, distance(heritage.nearest.distance_m)),
  };
}

/** 입력한 조건을 모두 적는다. 비운 것과 0은 다르다. */
export function conditionRows(conditions: Required<ZoneConditions>, bufferM: number): Row[] {
  const words = messages.conditions;
  const area = (value: number | null) => (value === null ? words.notEntered : formatArea(value));
  const floors = (value: number | null) => (value === null ? words.notEntered : words.floors(formatCount(value)));
  const depth = conditions.excavation_depth_m;
  return [
    [words.type, DEVELOPMENT_TYPE_LABELS[conditions.development_type]],
    [words.buildingArea, area(conditions.building_area_m2)],
    [words.infrastructureArea, area(conditions.infrastructure_area_m2)],
    [words.floorsAbove, floors(conditions.floors_above)],
    [words.floorsBelow, floors(conditions.floors_below)],
    [words.depth, depth === null ? words.notEntered : words.depthValue(upToTwoDecimals.format(depth))],
    [words.buffer, formatDistance(bufferM)],
  ];
}

export function impactView(impact: ZoneImpact) {
  const words = messages.conditions;
  const { min, max } = impact.excavation_in_high_risk_m2;
  const hasHigh = impact.high_risk_area_m2 > 0;
  const rows: Row[] = [[words.excavation, formatArea(impact.excavation_area_m2)]];
  if (impact.excavation_volume_m3 !== null) {
    rows.push([words.volume, words.volumeValue(formatCount(Math.floor(impact.excavation_volume_m3)))]);
  }
  if (hasHigh) {
    rows.push(
      [words.highArea, formatArea(impact.high_risk_area_m2)],
      [words.overlapRange, min === max ? formatArea(max) : `${formatArea(min)}–${formatArea(max)}`],
    );
  }
  const notes: string[] = [];
  if (impact.excavation_area_assumed) notes.push(words.assumed);
  if (!hasHigh) notes.push(words.noHighArea);
  else if (impact.avoidable_by_layout !== null) {
    notes.push(impact.avoidable_by_layout ? words.avoidable : words.unavoidable);
  }
  return { rows, notes };
}

/** 필수 고지 문구(`attribution`)는 분석 정보의 원문 그대로다. */
export function sourceEntries(sourceIds: readonly string[], sources: readonly SourceInfo[]) {
  const words = messages.sources;
  return sourceIds.map((id) => {
    const source = sources.find((item) => item.dataset_id === id);
    if (!source) {
      return { id, title: `${words.unknown} (${id})`, attribution: [] as readonly string[], retrieved: null };
    }
    const retrieved = source.retrieved_at ? words.retrieved(formatDate(source.retrieved_at)) : words.noRetrieved;
    return { id, title: source.title, attribution: source.attribution, retrieved };
  });
}

/** 비율과 90% 범위. 하나라도 없으면 `null`이다(비율만 따로 적지 않는다). */
function ranged(captured: Captured | null | undefined): { value: string; range: string } | null {
  if (!captured || captured.site_percent === null) return null;
  const range = intervalText(captured);
  return range === null ? null : { value: formatPercent(captured.site_percent), range };
}

/** 방법 두 문장, 상위 15% 면적의 결과와 무작위·근접도만 쓴 결과, 알려진 유산이 5km 안에 없을 때의 결과 */
export function validationSentences(validation: Validation): string[] {
  const words = messages.limits;
  const area = `${DISTANCE_AREA_PERCENT}%`;
  const interval = formatCount(validation.interval_percent);
  const random = validation.comparisons
    .find((item) => item.key === "random")
    ?.captured.find((item) => item.area_percent === DISTANCE_AREA_PERCENT);
  const randomText = formatPercent(random?.site_percent ?? DISTANCE_AREA_PERCENT);
  const top = ranged(validation.captured.find((item) => item.area_percent === DISTANCE_AREA_PERCENT));
  const proximity = ranged(
    validation.comparisons
      .find((item) => item.key === "proximity_only")
      ?.captured.find((item) => item.area_percent === DISTANCE_AREA_PERCENT),
  );

  const sentences = [
    ...methodSentences(validation),
    top ? words.top(area, top.value, interval, top.range) : words.topUnknown(area),
    words.random(randomText),
    // 값이나 범위가 없으면 뺀다. 두 결과를 견주는 말은 붙이지 않는다.
    ...(proximity ? [words.proximity(proximity.value, interval, proximity.range)] : []),
  ];

  const farRow = distanceRows(validation).find((row) => row.bufferM === FAR_BUFFER_M);
  if (farRow) {
    const distance = bufferText(FAR_BUFFER_M);
    const far = ranged(farRow.full);
    if (!far) sentences.push(words.farUnknown(distance));
    else if (farRow.belowRandom) {
      sentences.push(words.farBelow(distance, area, far.value, interval, far.range, randomText));
    } else sentences.push(words.far(distance, area, far.value, interval, far.range));
  }
  return sentences;
}

export function lawCheckedText({ law_checked_on }: ZoneAnalysis): string {
  return messages.checks.checkedOn(formatDate(law_checked_on));
}

export function analysisRows({ analysis, analyzed_at }: ZoneAnalysis, createdAt: string): Row[] {
  const words = messages.info;
  return [
    [words.analysisId, analysis.analysis_id],
    [words.modelVersion, analysis.model_version],
    [words.dataStatus, DATA_STATUS_LABELS[analysis.data_status]],
    [words.analyzedAt, formatDateTime(analyzed_at)],
    [words.createdAt, formatDateTime(createdAt)],
  ];
}

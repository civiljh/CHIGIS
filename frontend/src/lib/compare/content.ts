/**
 * 비교표의 내용을 만드는 순수 함수. 화면은 결과를 그리기만 한다.
 * 결과 화면에도 있는 값은 같은 함수와 같은 문구로 적어, 같은 구역의 같은 항목이 글자까지 같게 한다.
 * 값이 큰지 작은지는 판정하지 않고, 열의 순서는 받은 순서(구역 목록의 순서) 그대로다.
 */
import type { CheckStatus, ClassShare, MetricKey, ZoneAnalysis, ZonePart } from "@/lib/api";
import { formatArea, formatCount, formatDate, formatDistance, formatPercent, formatScore } from "@/lib/format";
import { analyzedShare } from "@/lib/zone/analyzed-share";
import {
  CHECK_STATUS_LABELS,
  DATA_STATUS_LABELS,
  DEVELOPMENT_TYPE_LABELS,
  ZONE_KIND_LABELS,
  zoneMessages,
} from "@/lib/zone/messages";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { compareMessages } from "./messages";

export type CompareCell =
  | { readonly kind: "text"; readonly lines: readonly string[] }
  | {
      readonly kind: "shares";
      readonly metric: MetricKey;
      readonly shares: readonly ClassShare[];
      /** 화면 낭독기가 등급 목록을 부르는 이름 */
      readonly label: string;
    };

export interface CompareRow {
  readonly key: string;
  readonly label: string;
  /** 구역마다 하나. `labels`와 같은 순서 */
  readonly cells: readonly CompareCell[];
}

export type CompareGroupKey =
  | "zone"
  | "risk"
  | "confidence"
  | "uncertainty"
  | "heritage"
  | "impact"
  | "checks"
  | "opinion";

export interface CompareGroup {
  readonly key: CompareGroupKey;
  readonly heading: string;
  /** 묶음 아래에 적는 읽는 법이나 한계. 없으면 null */
  readonly hint: string | null;
  readonly rows: readonly CompareRow[];
}

export interface Comparison {
  readonly labels: readonly string[];
  /** 분석 자료가 실제 자료가 아닐 때의 꼬리표 */
  readonly statusTags: readonly string[];
  readonly notices: readonly string[];
  readonly groups: readonly CompareGroup[];
  readonly analysisId: string;
  readonly analyzedOn: string;
  /** 유산 이름이 표에 나오는지(영어 화면의 비공식 영어 이름 안내) */
  readonly hasHeritageNames: boolean;
}

const words = compareMessages;
const result = zoneMessages.result;
/** '높음'의 등급 번호. 서버의 의견 문장이 '높음 이상'으로 세는 것과 같다. */
const HIGH_LEVEL = 4;
const CHECK_STATUSES: readonly CheckStatus[] = ["may_apply", "not_indicated", "unknown"];
const upToTwoDecimals = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });

type Cell<T> = (item: ZoneReportInput) => T;

const text = (...lines: readonly string[]): CompareCell => ({ kind: "text", lines });

function rowsFor(entries: readonly ZoneReportInput[]) {
  const row = (key: string, label: string, cell: Cell<CompareCell>): CompareRow => ({
    key,
    label,
    cells: entries.map(cell),
  });
  return {
    row,
    textRow: (key: string, label: string, line: Cell<string>) => row(key, label, (item) => text(line(item))),
    sharesRow: (metric: MetricKey, name: string, pick: (inside: ZonePart) => readonly ClassShare[]) =>
      row("classes", words.rows.classes, (item) => ({
        kind: "shares",
        metric,
        shares: pick(item.analysis.inside),
        label: words.shareLabel(item.zone.name, name),
      })),
  };
}

type Rows = ReturnType<typeof rowsFor>;

function zoneGroup(entries: readonly ZoneReportInput[], { row, textRow }: Rows): CompareGroup {
  const names = words.rows;
  const { notEntered, none, floors, meters } = words.values;
  const conditions = (item: ZoneReportInput) => item.analysis.impact.conditions;
  const area = (value: number | null) => (value === null ? notEntered : formatArea(value));
  const storeys = (value: number | null) => (value === null ? notEntered : floors(formatCount(value)));
  const depth = (value: number | null) => (value === null ? notEntered : meters(upToTwoDecimals.format(value)));

  const rows = [
    textRow("area", names.area, ({ analysis }) => formatArea(analysis.zone.area_m2)),
    textRow("analyzedShare", names.analyzedShare, ({ analysis }) => analyzedShare(analysis.zone).percent),
    textRow("developmentType", names.developmentType, (item) => DEVELOPMENT_TYPE_LABELS[conditions(item).development_type]),
    textRow("buildingArea", names.buildingArea, (item) => area(conditions(item).building_area_m2)),
    textRow("infrastructureArea", names.infrastructureArea, (item) => area(conditions(item).infrastructure_area_m2)),
    textRow("floorsAbove", names.floorsAbove, (item) => storeys(conditions(item).floors_above)),
    textRow("floorsBelow", names.floorsBelow, (item) => storeys(conditions(item).floors_below)),
    textRow("depth", names.depth, (item) => depth(conditions(item).excavation_depth_m)),
    textRow("buffer", names.buffer, ({ analysis }) => formatDistance(analysis.surroundings.buffer_m)),
  ];
  if (entries.some(({ analysis }) => analysis.warnings.length > 0)) {
    rows.push(
      row("warnings", names.warnings, ({ analysis }) =>
        analysis.warnings.length > 0 ? text(...analysis.warnings.map((warning) => warning.message)) : text(none),
      ),
    );
  }
  return { key: "zone", heading: words.groups.zone, hint: null, rows };
}

/** 등급표의 비율을 0.1 단위의 정수로 더해 서버가 쓰는 문장과 같은 숫자를 낸다. */
function highPercent(shares: readonly ClassShare[]): string {
  const tenths = shares
    .filter((share) => share.level >= HIGH_LEVEL)
    .reduce((sum, share) => sum + Math.round(share.percent * 10), 0);
  return formatPercent(tenths / 10);
}

function riskGroup(entries: readonly ZoneReportInput[], { textRow, sharesRow }: Rows): CompareGroup {
  const names = words.rows;
  const risk = ({ analysis }: ZoneReportInput) => analysis.inside.risk;
  // 네 유형 가운데 모든 구역에 있는 것만 행을 만든다(서버는 늘 네 가지를 준다).
  const types = entries[0]!.analysis.inside.types.filter(({ key }) =>
    entries.every(({ analysis }) => analysis.inside.types.some((type) => type.key === key)),
  );
  return {
    key: "risk",
    heading: words.groups.risk,
    hint: words.riskHint,
    rows: [
      sharesRow("risk", words.groups.risk, (inside) => inside.risk.classes),
      textRow("highShare", names.highShare, (item) => highPercent(risk(item).classes)),
      textRow("mean", names.mean, (item) => formatScore(risk(item).mean)),
      textRow("max", names.max, (item) => formatScore(risk(item).max)),
      ...types.map(({ key, name }) =>
        textRow(`type-${key}`, names.typeRisk(name), ({ analysis }) => {
          const type = analysis.inside.types.find((item) => item.key === key)!;
          return words.values.meanMax(formatScore(type.mean), formatScore(type.max));
        }),
      ),
    ],
  };
}

function reliabilityGroups(rows: Rows): CompareGroup[] {
  const names = words.rows;
  const { sharesRow, textRow } = rows;
  const inside = ({ analysis }: ZoneReportInput) => analysis.inside;
  return [
    {
      key: "confidence",
      heading: words.groups.confidence,
      hint: result.confidenceHint,
      rows: [
        sharesRow("confidence", words.groups.confidence, (part) => part.confidence.classes),
        textRow("mean", names.mean, (item) => formatScore(inside(item).confidence.mean)),
        textRow("lowest", names.lowest, (item) => formatScore(inside(item).confidence.min)),
      ],
    },
    {
      key: "uncertainty",
      heading: words.groups.uncertainty,
      hint: result.uncertaintyHint,
      rows: [
        sharesRow("uncertainty", words.groups.uncertainty, (part) => part.uncertainty.classes),
        textRow("mean", names.mean, (item) => formatScore(inside(item).uncertainty.mean)),
        textRow("highest", names.highest, (item) => formatScore(inside(item).uncertainty.max)),
      ],
    },
  ];
}

function heritageGroup({ row, textRow }: Rows): CompareGroup {
  const names = words.rows;
  const { count, nearbyCount, withKind } = words.values;
  return {
    key: "heritage",
    heading: words.groups.heritage,
    hint: result.heritageNote,
    rows: [
      row("overlaps", names.overlaps, ({ analysis }) => {
        const { overlaps } = analysis.heritage;
        if (overlaps.length === 0) return text(result.noOverlaps);
        return text(
          count(formatCount(overlaps.length)),
          ...overlaps.map((item) => withKind(item.name, ZONE_KIND_LABELS[item.zone])),
        );
      }),
      textRow("nearby", names.nearby, ({ analysis }) => {
        const distance = formatDistance(analysis.surroundings.buffer_m);
        const { length } = analysis.heritage.nearby;
        return length === 0 ? result.noNearby(distance) : nearbyCount(distance, formatCount(length));
      }),
      textRow("nearest", names.nearest, ({ analysis }) => {
        const { nearest } = analysis.heritage;
        if (nearest === null) return result.noNearestData;
        return nearest.distance_m === 0 ? result.touching : formatDistance(nearest.distance_m);
      }),
    ],
  };
}

function impactGroup({ row, textRow }: Rows): CompareGroup {
  const names = words.rows;
  const impactOf = ({ analysis }: ZoneReportInput) => analysis.impact;
  return {
    key: "impact",
    heading: words.groups.impact,
    hint: result.impactNote,
    rows: [
      row("excavation", names.excavation, (item) => {
        const { excavation_area_m2, excavation_area_assumed } = impactOf(item);
        const area = formatArea(excavation_area_m2);
        return excavation_area_assumed ? text(area, result.excavationAssumed) : text(area);
      }),
      textRow("highArea", names.highArea, (item) => {
        const { high_risk_area_m2 } = impactOf(item);
        return high_risk_area_m2 > 0 ? formatArea(high_risk_area_m2) : result.noHighArea;
      }),
      textRow("overlapRange", names.overlapRange, (item) => {
        const { high_risk_area_m2, excavation_in_high_risk_m2: range } = impactOf(item);
        if (!(high_risk_area_m2 > 0)) return result.noHighArea;
        return range.min === range.max ? formatArea(range.max) : `${formatArea(range.min)}–${formatArea(range.max)}`;
      }),
    ],
  };
}

function checksGroup(entries: readonly ZoneReportInput[], { row }: Rows): CompareGroup {
  const dates = [...new Set(entries.map(({ analysis }) => formatDate(analysis.law_checked_on)))];
  return {
    key: "checks",
    heading: words.groups.checks,
    hint: result.lawCheckedOn(dates.join(" · ")),
    rows: CHECK_STATUSES.map((status) =>
      row(status, CHECK_STATUS_LABELS[status], ({ analysis }) => {
        const titles = analysis.checks.filter((check) => check.status === status).map((check) => check.title);
        return titles.length > 0 ? text(...titles) : text(words.values.none);
      }),
    ),
  };
}

function opinionGroup({ row }: Rows): CompareGroup {
  return {
    key: "opinion",
    heading: words.groups.opinion,
    hint: result.notLegal,
    rows: [
      row("opinion", words.rows.opinion, ({ analysis }) => {
        const share = analyzedShare(analysis.zone);
        const { recommendation } = analysis;
        const lines = [share.heading, share.sentence, recommendation.text, ...recommendation.notes];
        return text(...lines.filter((line): line is string => line !== null));
      }),
    ],
  };
}

/** 주변 거리와 입력한 조건. 비움(null)과 0은 다르다. */
function conditionKey({ surroundings, impact: { conditions } }: ZoneAnalysis): string {
  return JSON.stringify([
    surroundings.buffer_m,
    conditions.development_type,
    conditions.building_area_m2,
    conditions.infrastructure_area_m2,
    conditions.floors_above,
    conditions.floors_below,
    conditions.excavation_depth_m,
  ]);
}

function noticesOf(entries: readonly ZoneReportInput[]): string[] {
  const notices: string[] = [];
  if (new Set(entries.map(({ analysis }) => conditionKey(analysis))).size > 1) notices.push(words.notices.conditions);
  // 응답의 면적은 0.1㎡ 단위라, 그 단위의 정수로 바꿔 정확히 10배인 경우를 가려낸다.
  const areas = entries.map(({ analysis }) => Math.round(analysis.zone.area_m2 * 10));
  if (Math.max(...areas) > Math.min(...areas) * 10) notices.push(words.notices.area);
  return notices;
}

function analyzedOnOf(entries: readonly ZoneReportInput[]): string {
  const dates = entries.map(({ analysis }) => formatDate(analysis.analyzed_at));
  if (new Set(dates).size === 1) return dates[0]!;
  return entries.map(({ zone }, index) => `${zone.name} ${dates[index]}`).join(", ");
}

/**
 * 같은 분석 ID의 결과 둘 이상을 받는다(`listCandidates`가 가려낸다).
 * `zone.name`은 열 머리글에 그대로 쓰므로, 같은 이름이 있으면 구별한 이름을 넣어 넘긴다.
 */
export function buildComparison(entries: readonly ZoneReportInput[]): Comparison {
  const [first] = entries;
  if (!first) throw new Error("비교할 구역이 없습니다.");
  const rows = rowsFor(entries);
  const statuses = new Set(entries.map(({ analysis }) => analysis.analysis.data_status));
  return {
    labels: entries.map(({ zone }) => zone.name),
    statusTags: [...statuses].filter((status) => status !== "real").map((status) => DATA_STATUS_LABELS[status]),
    notices: noticesOf(entries),
    groups: [
      zoneGroup(entries, rows),
      riskGroup(entries, rows),
      ...reliabilityGroups(rows),
      heritageGroup(rows),
      impactGroup(rows),
      checksGroup(entries, rows),
      opinionGroup(rows),
    ],
    analysisId: first.analysis.analysis.analysis_id,
    analyzedOn: analyzedOnOf(entries),
    hasHeritageNames: entries.some(({ analysis }) => analysis.heritage.overlaps.length > 0),
  };
}

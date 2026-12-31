/**
 * 대안 비교표의 내용을 만드는 순수 함수. 대안이 열, 항목이 행이며 순서는 정해 둔 그대로다.
 * 값의 크기를 판정하거나 순서를 바꾸지 않는다. 구역별 값을 더해 대안의 값을 만들지 않고, 서버가 준 값만 적는다.
 * 유산 이름이 아닌 서버의 글은 모르는 열쇠일 때만 쓴다(`lang`은 그 글의 언어).
 */
import type { CheckStatus, ClassShare, HeritageTypeKey, Level, MetricKey } from "@/lib/api";
import { HERITAGE_TYPE_KEYS } from "@/lib/api/check-common";
import { compareMessages } from "@/lib/compare/messages";
import { formatCount, formatDate, formatPercent, formatScore } from "@/lib/format";
import type { Language } from "@/lib/i18n/language";
import { CHECK_STATUS_LABELS, DEVELOPMENT_TYPE_LABELS, ZONE_KIND_LABELS, zoneMessages } from "@/lib/zone/messages";
import { buildAlternative, parseBuffer, type ResultState } from "./input";
import { alternativeMessages } from "./messages";
import type { Alternative, Digest, PlanZone, StoredResult } from "./model";
import * as values from "./values";
import type { Shown, Unit } from "./values";

export interface TableColumn {
  id: string;
  name: string;
  zones: readonly PlanZone[];
  /** 주변 거리의 입력값 */
  buffer: string;
  /** 지금 값인 결과(버전을 볼 때는 그때의 기록). 없으면 결과 줄은 비운다. */
  result: StoredResult | null;
  baseline: boolean;
}

export interface TableContext {
  language: Language;
  /** 유산 코드별 영어 이름(받지 못했으면 `null`) */
  heritageNames: Readonly<Record<string, string>> | null;
}

export interface TableLine {
  text: string;
  /** 글의 언어가 화면과 다를 수 있으면 적는다. */
  lang?: Language;
}

export type TableCell =
  | {
      readonly kind: "text";
      readonly lines: readonly TableLine[];
      readonly diff: string | null;
      /** 수 하나인 줄인데 수 대신 문장인 값(자료가 없다는 말 등) */
      readonly sentence?: true;
    }
  | {
      readonly kind: "shares";
      readonly metric: MetricKey;
      readonly shares: readonly ClassShare[];
      /** 화면 낭독기가 등급 목록을 부르는 이름 */
      readonly label: string;
    }
  | { readonly kind: "empty" };

export interface TableRow {
  readonly key: string;
  readonly label: string;
  /**
   * 값이 수 하나인 줄인지. 좁은 화면은 이 줄의 수만 이름 옆(오른쪽)에 두고, 글이나 이름이나 여러 수인 값은
   * 이름 아래에 왼쪽 맞춤으로 둔다.
   */
  readonly figure: boolean;
  /** 열마다 하나 */
  readonly cells: readonly TableCell[];
}

export type GroupKey =
  | "size"
  | "risk"
  | "confidence"
  | "uncertainty"
  | "heritage"
  | "impact"
  | "checks"
  | "opinion"
  | "warnings";

export interface TableGroup {
  readonly key: GroupKey;
  readonly heading: string;
  /** 묶음 아래에 적는 읽는 법이나 한계 */
  readonly hint: string | null;
  readonly rows: readonly TableRow[];
}

export interface AlternativeTable {
  readonly groups: readonly TableGroup[];
  readonly notices: readonly string[];
  /** 유산 이름이 표에 나오는지(영어 화면의 비공식 영어 이름 안내) */
  readonly hasHeritageNames: boolean;
}

/** '높음'의 등급 번호. 서버의 의견 문장이 '높음 이상'으로 세는 것과 같다. */
const HIGH_LEVEL = 4;
const CHECK_STATUSES: readonly CheckStatus[] = ["may_apply", "not_indicated", "unknown"];
const EMPTY: TableCell = { kind: "empty" };

const lines = (...texts: readonly string[]): TableCell => ({
  kind: "text",
  lines: texts.map((text) => ({ text })),
  diff: null,
});

/** 기준안과 견줄 수 있는 결과인지: 둘 다 결과가 있고 분석 ID가 같다. */
function comparable(column: TableColumn, base: TableColumn | undefined): base is TableColumn {
  return (
    base !== undefined &&
    !column.baseline &&
    column.result !== null &&
    base.result !== null &&
    column.result.digest.analysisId === base.result.digest.analysisId
  );
}

interface NumberCell {
  value: Shown;
  /** 값 아래 줄에 덧붙이는 글(이름 목록 등) */
  extra?: readonly TableLine[];
  /** 수 대신 문장인 값 */
  sentence?: true;
}

/** 수 하나인 줄에 둘 문장 */
const sentence = (text: string, units: number | null): NumberCell => ({ value: { text, units }, sentence: true });

function builder(columns: readonly TableColumn[]) {
  const base = columns.find((column) => column.baseline);
  const row = (key: string, label: string, cell: (column: TableColumn) => TableCell, figure = false): TableRow => ({
    key,
    label,
    figure,
    cells: columns.map(cell),
  });
  /** 결과가 있어야 적는 줄 */
  const resultRow = (key: string, label: string, cell: (digest: Digest, column: TableColumn) => TableCell) =>
    row(key, label, (column) => (column.result ? cell(column.result.digest, column) : EMPTY));
  /** 셀 수 있는 값의 줄. 기준안 열의 같은 값과 견줘 차이를 적는다. 이름 목록이나 문장이 값인 줄은 `figure`를 끈다. */
  const numberRow = (
    key: string,
    label: string,
    unit: Unit,
    pick: (column: TableColumn & { result: StoredResult }) => NumberCell,
    { figure = true }: { figure?: boolean } = {},
  ) =>
    row(
      key,
      label,
      (column) => {
        if (!column.result) return EMPTY;
        const own = pick(column as TableColumn & { result: StoredResult });
        const diff = comparable(column, base)
          ? values.difference(own.value, pick(base as TableColumn & { result: StoredResult }).value, unit)
          : null;
        const lines = [{ text: own.value.text }, ...(own.extra ?? [])];
        return { kind: "text", lines, diff, ...(own.sentence ? { sentence: true as const } : {}) };
      },
      figure,
    );
  return { base, row, resultRow, numberRow };
}

type Builder = ReturnType<typeof builder>;

const sharesCell = (metric: MetricKey, name: string, groupName: string, digest: Digest): TableCell => ({
  kind: "shares",
  metric,
  shares: alternativeMessages.levels.map((label, index) => {
    const { area, percent } = digest[metric].shares[index]!;
    return { level: (index + 1) as Level, label, area_m2: area, percent };
  }),
  label: alternativeMessages.values.shareLabel(name, groupName),
});

function sizeGroup(columns: readonly TableColumn[], build: Builder): TableGroup {
  const { row, resultRow, numberRow, base } = build;
  const names = alternativeMessages.rows;
  const words = alternativeMessages.values;
  const rows: TableRow[] = [
    row("zones", names.zones, (column) => lines(...column.zones.map((zone) => zone.name))),
    row("developmentType", names.developmentType, (column) =>
      lines(
        ...column.zones.map(({ name, form }) =>
          words.named(
            name,
            form.developmentType === "" ? words.notChosen : DEVELOPMENT_TYPE_LABELS[form.developmentType],
          ),
        ),
      ),
    ),
    // 입력값이라 결과가 없어도 적는다. 차이는 다른 줄처럼 둘 다 지금 값일 때만 적는다.
    row(
      "buffer",
      names.buffer,
      (column) => {
        const meters = parseBuffer(column.buffer);
        if (meters === null) return EMPTY;
        const value = values.distance(meters);
        const other = comparable(column, base) ? parseBuffer(base.buffer) : null;
        const diff = other === null ? null : values.difference(value, values.distance(other), "distance");
        return { kind: "text", lines: [{ text: value.text }], diff };
      },
      true,
    ),
    numberRow("area", names.area, "area", ({ result }) => ({ value: values.area(result.digest.area) })),
  ];
  if (columns.some((column) => (column.result?.digest.overlapArea ?? 0) > 0)) {
    rows.push(
      resultRow("sumOverlap", names.sumOverlap, (digest) =>
        lines(words.sum(values.area(digest.sumArea).text), words.overlap(values.area(digest.overlapArea).text)),
      ),
    );
  }
  rows.push(
    numberRow("analyzedShare", names.analyzedShare, "percent", ({ result }) => ({
      value: values.analyzed(result.digest),
    })),
  );
  return { key: "size", heading: alternativeMessages.groups.size, hint: null, rows };
}

/** 등급표의 비율을 0.1 단위의 정수로 더해 서버가 쓰는 문장과 같은 수를 낸다. */
function highTenths(digest: Digest): number {
  return digest.risk.shares.slice(HIGH_LEVEL - 1).reduce((sum, share) => sum + Math.round(share.percent * 10), 0);
}

function riskGroup(columns: readonly TableColumn[], build: Builder): TableGroup {
  const { row, resultRow, numberRow } = build;
  const names = alternativeMessages.rows;
  const words = alternativeMessages.values;
  const heading = alternativeMessages.groups.risk;
  const rows: TableRow[] = [
    row("classes", names.classes, (column) =>
      column.result ? sharesCell("risk", column.name, heading, column.result.digest) : EMPTY,
    ),
    numberRow("highShare", names.highShare, "percent", ({ result }) => ({
      value: values.percent(highTenths(result.digest) / 10),
    })),
    numberRow("highArea", names.highArea, "area", ({ result }) => {
      const area = result.digest.impact.highRiskArea;
      return area > 0 ? { value: values.area(area) } : sentence(zoneMessages.result.noHighArea, 0);
    }),
    numberRow("mean", names.mean, "score", ({ result }) => ({ value: values.score(result.digest.risk.mean) })),
    numberRow("max", names.max, "score", ({ result }) => ({ value: values.score(result.digest.risk.max) })),
  ];
  if (columns.some((column) => column.zones.length >= 2)) {
    rows.push(
      resultRow("zoneHighShare", names.zoneHighShare, (digest, column) =>
        lines(
          ...column.zones.map((zone, index) => {
            const percent = digest.zoneHighShares[index];
            return words.spaced(zone.name, percent === undefined ? words.none : formatPercent(percent));
          }),
        ),
      ),
    );
  }
  rows.push(
    ...HERITAGE_TYPE_KEYS.map((key: HeritageTypeKey) =>
      resultRow(`type-${key}`, names.typeRisk(alternativeMessages.types[key]), (digest) => {
        const type = digest.types.find((item) => item.key === key);
        return type ? lines(words.meanMax(formatScore(type.mean), formatScore(type.max))) : EMPTY;
      }),
    ),
  );
  return { key: "risk", heading, hint: compareMessages.riskHint, rows };
}

function reliabilityGroups(build: Builder): TableGroup[] {
  const { row, numberRow } = build;
  const names = alternativeMessages.rows;
  const groups = alternativeMessages.groups;
  const shares = (metric: "confidence" | "uncertainty") =>
    row("classes", names.classes, (column) =>
      column.result ? sharesCell(metric, column.name, groups[metric], column.result.digest) : EMPTY,
    );
  return [
    {
      key: "confidence",
      heading: groups.confidence,
      hint: zoneMessages.result.confidenceHint,
      rows: [
        shares("confidence"),
        numberRow("mean", names.mean, "score", ({ result }) => ({
          value: values.score(result.digest.confidence.mean),
        })),
        numberRow("lowest", names.lowest, "score", ({ result }) => ({
          value: values.score(result.digest.confidence.min),
        })),
      ],
    },
    {
      key: "uncertainty",
      heading: groups.uncertainty,
      hint: zoneMessages.result.uncertaintyHint,
      rows: [
        shares("uncertainty"),
        numberRow("mean", names.mean, "score", ({ result }) => ({
          value: values.score(result.digest.uncertainty.mean),
        })),
        numberRow("highest", names.highest, "score", ({ result }) => ({
          value: values.score(result.digest.uncertainty.max),
        })),
      ],
    },
  ];
}

/** 영어 화면은 영어 이름을 찾고, 없으면 한국어 이름에 언어를 적는다. */
function heritageName(code: string, korean: string, context: TableContext): TableLine {
  if (context.language === "ko") return { text: korean };
  const english = context.heritageNames?.[code];
  return english ? { text: english } : { text: korean, lang: "ko" };
}

function heritageGroup(build: Builder, context: TableContext): TableGroup {
  const { numberRow } = build;
  const names = alternativeMessages.rows;
  const words = alternativeMessages.values;
  const result_ = zoneMessages.result;
  return {
    key: "heritage",
    heading: alternativeMessages.groups.heritage,
    hint: result_.heritageNote,
    rows: [
      numberRow(
        "overlaps",
        names.overlaps,
        "count",
        ({ result }) => {
          const { overlaps } = result.digest.heritage;
          if (overlaps.length === 0) return { value: { text: result_.noOverlaps, units: 0 } };
          return {
            value: { text: words.count(formatCount(overlaps.length)), units: overlaps.length },
            extra: overlaps.map(({ code, name, zone }) => {
              const found = heritageName(code, name, context);
              return { ...found, text: words.withKind(found.text, ZONE_KIND_LABELS[zone]) };
            }),
          };
        },
        { figure: false },
      ),
      numberRow(
        "nearby",
        names.nearby,
        "count",
        ({ result }) => {
          const distance = values.distance(result.input.buffer_m).text;
          const { nearby } = result.digest.heritage;
          const text = nearby === 0 ? result_.noNearby(distance) : words.nearbyCount(distance, formatCount(nearby));
          return { value: { text, units: nearby } };
        },
        { figure: false },
      ),
      numberRow(
        "nearest",
        names.nearest,
        "distance",
        ({ result }) => {
          const { nearest } = result.digest.heritage;
          if (nearest === null) return { value: { text: result_.noNearestData, units: null } };
          return { value: nearest === 0 ? { text: result_.touching, units: 0 } : values.distance(nearest) };
        },
        { figure: false },
      ),
    ],
  };
}

function impactGroup(build: Builder): TableGroup {
  const { numberRow, resultRow } = build;
  const names = alternativeMessages.rows;
  const words = alternativeMessages.values;
  return {
    key: "impact",
    heading: alternativeMessages.groups.impact,
    hint: zoneMessages.result.impactNote,
    rows: [
      numberRow("excavation", names.excavation, "area", ({ result }) => {
        const { excavationArea, zonesAssumed } = result.digest.impact;
        const extra = zonesAssumed > 0 ? [{ text: words.zonesAssumed(zonesAssumed) }] : [];
        return { value: values.area(excavationArea), extra };
      }),
      numberRow("volume", names.volume, "volume", ({ result }) => {
        const { volume, zonesWithoutDepth } = result.digest.impact;
        if (volume === null) return sentence(words.noDepth, null);
        const extra = zonesWithoutDepth > 0 ? [{ text: words.zonesWithoutDepth(zonesWithoutDepth) }] : [];
        return { value: values.volume(volume), extra };
      }),
      resultRow("overlapRange", names.overlapRange, (digest) => {
        const { highRiskArea, overlapMin, overlapMax } = digest.impact;
        if (!(highRiskArea > 0)) return lines(zoneMessages.result.noHighArea);
        const max = values.area(overlapMax).text;
        return lines(overlapMin === overlapMax ? max : `${values.area(overlapMin).text}–${max}`);
      }),
    ],
  };
}

/** 사전에 있는 열쇠면 화면 언어의 글, 없으면 저장해 둔 서버의 글 */
function known(dictionary: object, key: string, fallback: string, digest: Digest): TableLine {
  return Object.hasOwn(dictionary, key)
    ? { text: (dictionary as Readonly<Record<string, string>>)[key]! }
    : { text: fallback, lang: digest.language };
}

function checksGroup(columns: readonly TableColumn[], build: Builder): TableGroup {
  const { resultRow } = build;
  const dates = [...new Set(columns.flatMap((c) => (c.result ? [formatDate(c.result.digest.lawCheckedOn)] : [])))];
  return {
    key: "checks",
    heading: alternativeMessages.groups.checks,
    hint: dates.length > 0 ? zoneMessages.result.lawCheckedOn(dates.join(" · ")) : null,
    rows: CHECK_STATUSES.map((status) =>
      resultRow(status, CHECK_STATUS_LABELS[status], (digest) => {
        const titles = digest.checks
          .filter((check) => check.status === status)
          .map((check) => known(alternativeMessages.checks, check.key, check.title, digest));
        return titles.length > 0
          ? { kind: "text", lines: titles, diff: null }
          : lines(alternativeMessages.values.none);
      }),
    ),
  };
}

function opinionGroup(build: Builder): TableGroup {
  const { resultRow } = build;
  return {
    key: "opinion",
    heading: alternativeMessages.groups.opinion,
    hint: zoneMessages.result.notLegal,
    rows: [
      resultRow("opinion", alternativeMessages.rows.opinion, (digest, column) => {
        const { key, text, zoneIndexes } = digest.opinion;
        const zones = zoneIndexes.flatMap((index) => column.zones[index]?.name ?? []);
        return {
          kind: "text",
          lines: [
            known(alternativeMessages.opinions, key, text, digest),
            { text: alternativeMessages.values.zones(zones.join(", ")) },
          ],
          diff: null,
        };
      }),
    ],
  };
}

/** 저장해 둔 값으로 서버의 주의 문장을 화면 언어로 다시 적는다. 모르는 종류는 서버의 글을 쓴다. */
export function warningLine(warning: { code: string; message: string }, digest: Digest): TableLine {
  const words = alternativeMessages.warnings;
  const set = digest.zoneCount === 1 ? words.single : words.several;
  // 서버의 `whole_area`처럼 소수점 아래를 버리고 세 자리씩 끊는다.
  const whole = (value: number) => formatCount(Math.floor(Math.round(value * 1e6) / 1e6));
  switch (warning.code) {
    case "zone_smaller_than_cell":
      return { text: set.zone_smaller_than_cell };
    case "zone_partly_water":
      return { text: set.zone_partly_water(whole(digest.excludedArea)) };
    case "zone_partly_outside": {
      // 서버의 `_outside_tenths`와 같은 셈: 분석한 땅과 수면의 비율을 버려 100%에서 뺀다.
      const tenths = (value: number) => Math.round(value * 10);
      const covered = tenths(digest.analyzedArea) + tenths(digest.excludedArea);
      const outside = (1000 - Math.floor((covered * 1000) / Math.max(1, tenths(digest.area)))) / 10;
      const share = outside >= 100 ? words.almostAll : words.outsideShare(outside.toFixed(1));
      return { text: set.zone_partly_outside(whole(digest.outsideArea), share) };
    }
    case "far_from_known_sites":
      return { text: set.far_from_known_sites };
    case "zones_overlap":
      return { text: words.overlap(whole(digest.overlapArea)) };
    case "depth_missing":
      return { text: words.depthMissing(digest.impact.zonesWithoutDepth) };
    default:
      return { text: warning.message, lang: digest.language };
  }
}

function warningsGroup(columns: readonly TableColumn[], build: Builder): TableGroup[] {
  if (!columns.some((column) => (column.result?.digest.warnings.length ?? 0) > 0)) return [];
  const rows = [
    build.resultRow("warnings", alternativeMessages.rows.warnings, (digest) =>
      digest.warnings.length > 0
        ? { kind: "text", lines: digest.warnings.map((warning) => warningLine(warning, digest)), diff: null }
        : lines(alternativeMessages.values.none),
    ),
  ];
  return [{ key: "warnings", heading: alternativeMessages.groups.warnings, hint: null, rows }];
}

function noticesOf(columns: readonly TableColumn[]): string[] {
  const notices: string[] = [];
  // 응답의 면적은 0.1㎡ 단위라, 그 단위의 정수로 바꿔 정확히 10배인 경우를 가려낸다.
  const areas = columns.flatMap((column) => (column.result ? [Math.round(column.result.digest.area * 10)] : []));
  if (areas.length > 1 && Math.max(...areas) > Math.min(...areas) * 10) {
    notices.push(alternativeMessages.notices.area);
  }
  const buffers = new Set(columns.flatMap((column) => parseBuffer(column.buffer) ?? []));
  if (buffers.size > 1) notices.push(alternativeMessages.notices.buffer);
  return notices;
}

export function buildTable(columns: readonly TableColumn[], context: TableContext): AlternativeTable {
  const build = builder(columns);
  return {
    groups: [
      sizeGroup(columns, build),
      riskGroup(columns, build),
      ...reliabilityGroups(build),
      heritageGroup(build, context),
      impactGroup(build),
      checksGroup(columns, build),
      opinionGroup(build),
      ...warningsGroup(columns, build),
    ],
    notices: noticesOf(columns),
    hasHeritageNames: columns.some((column) => (column.result?.digest.heritage.overlaps.length ?? 0) > 0),
  };
}

/** 열 머리글의 상태 글. 지금 값이거나 아직 알 수 없으면 `null` */
export function statusLine(alternative: Alternative, state: ResultState | "unknown"): string | null {
  const words = alternativeMessages.status;
  switch (state) {
    case "none":
      return words.none;
    case "edited":
      return words.edited;
    case "server":
      return words.server;
    case "invalid": {
      const built = buildAlternative(alternative);
      if (built.ok) return null;
      const names = alternative.zones.filter((zone) => built.zoneIds.includes(zone.id)).map((zone) => zone.name);
      return words.invalid([...(built.bufferInvalid ? [words.invalidBuffer] : []), ...names].join(", "));
    }
    default:
      return null;
  }
}

/** 서버의 자료 목록을 화면에 놓을 모양으로 고른다. 값을 새로 만들거나 점수로 합치지 않는다. */
import type { QualityStatus, Dataset, QualityCheck, SourceInfo } from "@/lib/api";
import { formatCount, formatDate } from "@/lib/format";
import { qualityMessages as text } from "./messages";

export interface DatasetSection {
  key: "used" | "unused" | "all";
  /** 나누지 않았으면 `null` */
  heading: string | null;
  note: string | null;
  datasets: readonly Dataset[];
}

/** 분석 정보의 출처에 있는 자료를 "쓴 자료"로 나눈다. 분석 정보가 없으면(`null`) 나누지 않는다. */
export function datasetSections(
  datasets: readonly Dataset[],
  sources: readonly SourceInfo[] | null,
): readonly DatasetSection[] {
  if (sources === null) return [{ key: "all", heading: null, note: null, datasets }];
  const used = new Set(sources.map((source) => source.dataset_id));
  const sections: DatasetSection[] = [
    { key: "used", heading: text.groups.used, note: null, datasets: datasets.filter((item) => used.has(item.dataset_id)) },
    {
      key: "unused",
      heading: text.groups.unused,
      note: text.groups.unusedNote,
      datasets: datasets.filter((item) => !used.has(item.dataset_id)),
    },
  ];
  return sections.filter((section) => section.datasets.length > 0);
}

/** 모르는 값을 빈칸이나 0으로 두지 않는다. */
export function known(value: string | null): string {
  return value === null || value.trim() === "" ? text.unknown : value;
}

/** 받은 기록이 없는 값. 수집 기록에 문제가 있으면 받지 않았다고 말하지 않는다. */
const absent = (item: Dataset): string => (item.problem === null ? text.notFetched : text.unknown);

export type SummaryColumn = keyof typeof text.table.columns;

export const SUMMARY_COLUMNS: readonly SummaryColumn[] = ["org", "retrieved", "validTime", "count", "license", "checks"];

export function summaryValues(item: Dataset): Readonly<Record<SummaryColumn, string>> {
  const { quality } = item;
  return {
    org: item.source_org,
    retrieved: item.retrieved_at === null ? absent(item) : formatDate(item.retrieved_at),
    validTime: known(item.valid_time),
    // 자료마다 세는 것이 달라(건, 화소, 장) 응답의 단위를 붙인다.
    count: item.record_count === null ? absent(item) : text.recordCount(formatCount(item.record_count), item.record_unit),
    license: text.license[item.license_status],
    checks: quality === null ? absent(item) : text.counts(quality.summary.warn, quality.summary.fail, quality.summary.pass),
  };
}

/** 사용자가 살펴볼 검사가 있는지. 있는 자료는 처음부터 펼쳐 둔다. */
export function hasProblemChecks(item: Dataset): boolean {
  return item.quality?.checks.some((check) => check.status !== "pass") ?? false;
}

const ORDER: Readonly<Record<QualityStatus, number>> = { fail: 0, warn: 1, pass: 2 };

/** 실패, 확인 필요, 통과 순. 같은 결과끼리는 서버의 순서를 지킨다. */
export function sortChecks(checks: readonly QualityCheck[]): readonly QualityCheck[] {
  return [...checks].sort((a, b) => ORDER[a.status] - ORDER[b.status]);
}

/** 기대값. 문장과 숫자만 적는다. 객체·목록은 읽을 수 있는 모양이 아니어서 검사 설명만 보인다. */
export function expectedText(expected: unknown): string | null {
  if (typeof expected === "number") return String(expected);
  return typeof expected === "string" && expected.trim() !== "" ? expected : null;
}

/** 서버가 긴 목록을 자르고 마지막에 덧붙이는 줄 (`catalog/quality.py`, 영어는 `i18n/phrases/quality.tsv`) */
const OMITTED = /^… (?:외 (\d+)건|and (\d+) more)$/;

export function splitItems(items: readonly string[]): { listed: readonly string[]; omitted: number | null } {
  const match = OMITTED.exec(items[items.length - 1] ?? "");
  return match ? { listed: items.slice(0, -1), omitted: Number(match[1] ?? match[2]) } : { listed: items, omitted: null };
}

/** 처음에 보이는 문제 항목의 수 */
export const ITEMS_AT_FIRST = 10;

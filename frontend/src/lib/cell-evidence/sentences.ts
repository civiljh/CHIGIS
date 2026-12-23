/** 격자 상세(`CellDetail`)의 값으로 근거 문장을 만드는 순수 함수. 응답에 없는 이유나 수치를 만들지 않는다. */
import type { CellDetail, CellType, Factor, HeritageTypeKey } from "@/lib/api";
import { formatCount, formatDistance, formatPercent } from "@/lib/format";
import { boundText } from "./format";
import { evidenceMessages } from "./messages.ko";

export type ShareComparison = "more" | "less" | "same";

export interface FactorShares {
  sitePercent: number;
  areaPercent: number;
  comparison: ShareComparison;
  sentence: string;
  /** 비교 결과의 문구 */
  label: string;
}

/** 화면에 적는 숫자가 같으면 차이가 없는 것으로 본다. */
export function compareShares(sitePercent: number, areaPercent: number): ShareComparison {
  if (formatPercent(sitePercent) === formatPercent(areaPercent)) return "same";
  return sitePercent > areaPercent ? "more" : "less";
}

/** 아래 끝이나 위 끝이 `null`이면 그쪽이 열린 구간이다. 둘 다 없으면 구간 문구가 없다. */
export function rangeText(rangeMin: number | null, rangeMax: number | null, unit: string): string | null {
  const { below, atLeast, between } = evidenceMessages.environment;
  if (rangeMin === null) return rangeMax === null ? null : below(boundText(rangeMax, unit));
  if (rangeMax === null) return atLeast(boundText(rangeMin, unit));
  return between(boundText(rangeMin, unit), boundText(rangeMax, unit));
}

/** 비율이 하나라도 없으면 비교하지 않는다(`null`을 0으로 바꾸지 않는다). */
export function factorShares(factor: Factor): FactorShares | null {
  const { site_percent: site, area_percent: area } = factor;
  if (site === null || area === null) return null;
  const messages = evidenceMessages.environment;
  const range = rangeText(factor.range_min, factor.range_max, factor.unit);
  const [siteText, areaText] = [formatPercent(site), formatPercent(area)];
  const comparison = compareShares(site, area);
  return {
    sitePercent: site,
    areaPercent: area,
    comparison,
    sentence: range === null ? messages.sharesNoRange(siteText, areaText) : messages.shares(siteText, areaText, range),
    label: messages[comparison],
  };
}

/** 받침이 있으면 "을", 없으면 "를" */
export function withObjectParticle(word: string): string {
  const code = word.charCodeAt(word.length - 1);
  if (code < 0xac00 || code > 0xd7a3) return `${word}을(를)`;
  return `${word}${(code - 0xac00) % 28 === 0 ? "를" : "을"}`;
}

/** 유형 점수를 어떻게 만들었는지. 실제로 쓴 요소만 적는다. */
export function basisSentences(type: CellType): string[] {
  const messages = evidenceMessages.types;
  const names = type.components.map((component) => component.name);
  const [only, ...others] = names;
  if (only === undefined) return [];
  if (others.length > 0) return [messages.average(withObjectParticle(names.join(", ")))];
  if (type.small_sample && type.components[0]?.key === "proximity") {
    return [messages.smallSample(formatCount(type.site_count)), messages.rankOnly];
  }
  return [messages.single(only)];
}

export function nearestText(nearestSiteM: number): string {
  const messages = evidenceMessages.proximity;
  return nearestSiteM === 0 ? messages.overlaps : messages.nearest(formatDistance(nearestSiteM));
}

export function hasFarWarning(cell: CellDetail): boolean {
  return cell.warnings.some((warning) => warning.code === "far_from_known_sites");
}

/** 환경 유사도를 쓰는 유형인가(표본이 적은 유형은 쓰지 않는다). */
export function usesEnvironment(type: CellType): boolean {
  return type.components.some((component) => component.key === "environment");
}

/**
 * 알려진 유산에서 먼 격자에서 처음부터 펼쳐 보일 유형. 펼치는 까닭이 환경 유사도를 보이는 것이므로
 * 응답 순서로 환경 유사도를 쓰는 첫 유형이다. 먼 격자가 아니거나 그런 유형이 없으면 `null`
 */
export function autoOpenType(cell: CellDetail): HeritageTypeKey | null {
  if (!hasFarWarning(cell)) return null;
  return cell.types.find(usesEnvironment)?.key ?? null;
}

/** 먼 격자의 근접도 아래 안내. 환경 유사도를 보라는 말은 그 유형에 환경 유사도가 있을 때만 붙인다. */
export function farNoteText(withEnvironment: boolean): string {
  const { farNote, farNoteEnvironment } = evidenceMessages.proximity;
  return withEnvironment ? `${farNote} ${farNoteEnvironment}` : farNote;
}

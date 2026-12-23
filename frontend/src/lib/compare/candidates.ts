/** 어느 구역을 비교할 수 있고 어느 것을 고를지 정하는 규칙 */
import type { ZoneRecord } from "@/lib/zone/record";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { isResultCurrent } from "@/lib/zone/request";
import type { ZoneResult } from "@/lib/zone/store";
import { compareMessages } from "./messages.ko";

export const MAX_COMPARED = 3;

/** not-analyzed: 결과 없음 · stale: 값이 바뀜 · other-analysis: 가장 최근 분석과 ID가 다름 */
export type CandidateState = "ready" | "not-analyzed" | "stale" | "other-analysis";

export interface Candidate {
  readonly id: string;
  /** 체크 상자, 열 머리글, 좁은 화면의 항목 이름에 같이 쓰는 이름 */
  readonly label: string;
  readonly state: CandidateState;
  /** 고를 수 있을 때만 있다. `zone.name`은 `label`이다. */
  readonly input: ZoneReportInput | null;
}

type Results = Readonly<Record<string, ZoneResult>>;

/** 화면에서 같아 보이는 이름은 같은 것으로 친다(공백 수, 조합형 글자). */
const nameKey = (name: string): string => name.normalize("NFC").replace(/\s+/g, " ").trim();

function labelsOf(zones: readonly ZoneRecord[]): string[] {
  const counts = new Map<string, number>();
  for (const { name } of zones) counts.set(nameKey(name), (counts.get(nameKey(name)) ?? 0) + 1);
  return zones.map(({ name }, index) =>
    counts.get(nameKey(name)) === 1 ? name : compareMessages.numberedName(name, index + 1),
  );
}

/** 가장 늦게 분석한 결과의 분석 ID. 서버가 분석을 바꾼 사이에 분석한 구역을 가려낸다. */
function latestAnalysisId(results: readonly (ZoneResult | null)[]): string | null {
  let latest: { id: string; at: number } | null = null;
  for (const result of results) {
    if (!result) continue;
    const at = Date.parse(result.analysis.analyzed_at);
    if (!latest || at > latest.at) latest = { id: result.analysis.analysis.analysis_id, at };
  }
  return latest?.id ?? null;
}

/** 구역 목록의 순서 그대로 */
export function listCandidates(zones: readonly ZoneRecord[], results: Results): Candidate[] {
  const labels = labelsOf(zones);
  const current = zones.map((zone) => {
    const result = results[zone.id];
    return result && isResultCurrent(zone, result.request) ? result : null;
  });
  const latest = latestAnalysisId(current);

  return zones.map((zone, index): Candidate => {
    const label = labels[index]!;
    const result = current[index];
    const without = (state: CandidateState): Candidate => ({ id: zone.id, label, state, input: null });
    if (!result) return without(results[zone.id] ? "stale" : "not-analyzed");
    if (result.analysis.analysis.analysis_id !== latest) return without("other-analysis");
    return {
      id: zone.id,
      label,
      state: "ready",
      input: { zone: { name: label, geometry: zone.geometry }, request: result.request, analysis: result.analysis },
    };
  });
}

/** 오래되지 않은 결과가 있는 구역의 수(분석 ID가 달라도 센다) */
export function countAnalyzed(candidates: readonly Candidate[]): number {
  return candidates.filter(({ state }) => state === "ready" || state === "other-analysis").length;
}

/** 고른 ID 가운데 지금 고를 수 있는 것을 목록의 순서로, 셋까지 */
export function selectedCandidates(candidates: readonly Candidate[], chosen: readonly string[]): Candidate[] {
  return candidates.filter(({ id, state }) => state === "ready" && chosen.includes(id)).slice(0, MAX_COMPARED);
}

export function defaultSelection(candidates: readonly Candidate[]): string[] {
  return selectedCandidates(candidates, candidates.map(({ id }) => id)).map(({ id }) => id);
}

export function toggleSelection(candidates: readonly Candidate[], chosen: readonly string[], id: string): string[] {
  const current = selectedCandidates(candidates, chosen).map((item) => item.id);
  if (current.includes(id)) return current.filter((other) => other !== id);
  if (current.length >= MAX_COMPARED) return current;
  return selectedCandidates(candidates, [...current, id]).map((item) => item.id);
}

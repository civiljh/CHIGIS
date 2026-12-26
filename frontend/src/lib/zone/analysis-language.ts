/** 분석 응답의 서버 문장이 어느 언어인지와, 다른 언어로 다시 받아 바꾸는 규칙. 구역 패널과 보고서가 함께 쓴다. */
import type { ZoneAnalysis } from "@/lib/api";
import type { Language } from "@/lib/i18n/language";

/** 응답의 모양은 서버가 정하므로 언어는 응답에 넣지 않고 따로 적어 둔다. */
const languages = new WeakMap<ZoneAnalysis, Language>();

/** `language`는 요청을 보낼 때의 화면 언어다. */
export function noteAnalysisLanguage(analysis: ZoneAnalysis, language: Language): void {
  languages.set(analysis, language);
}

export function analysisLanguage(analysis: ZoneAnalysis): Language | undefined {
  return languages.get(analysis);
}

/**
 * 다른 언어로 다시 받은 분석으로 바꾼다. 분석 ID가 다르면(서버의 자료가 바뀌면) 값도 달라질 수 있어 바꾸지 않는다(null).
 * 분석 시각은 처음 것을 둔다. 사용자가 다시 분석한 것이 아니다.
 */
export function relocalized(previous: ZoneAnalysis, fresh: ZoneAnalysis): ZoneAnalysis | null {
  if (fresh.analysis.analysis_id !== previous.analysis.analysis_id) return null;
  return { ...fresh, analyzed_at: previous.analyzed_at };
}

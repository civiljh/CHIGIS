"use client";

import { useEffect, useState } from "react";
import { analyzeZone, isAbortError, type ZoneAnalysis } from "@/lib/api";
import type { Language } from "@/lib/i18n/language";
import { relocalized } from "@/lib/zone/analysis-language";
import type { ZoneReportInput } from "@/lib/zone/report-input";

export interface LocalizedAnalysis {
  analysis: ZoneAnalysis;
  /** `analysis`의 서버 문장을 받은 언어 */
  from: Language;
  /** 지금 언어의 분석을 받는 중 */
  pending: boolean;
  /** 받지 못했거나 분석 ID가 달라, 저장한 분석을 그대로 둔다. */
  failed: boolean;
}

/**
 * 지금 언어의 분석. 보고서를 만든 언어(`saved`)와 다르면 저장한 요청을 다시 분석해 서버 문장만 바꾼다.
 * 값과 만든 시각은 바꾸지 않는다(분석 시각도 처음 것을 둔다).
 */
export function useLocalizedAnalysis(input: ZoneReportInput, saved: Language, language: Language): LocalizedAnalysis {
  const [fetched, setFetched] = useState<{ language: Language; analysis: ZoneAnalysis | null } | null>(null);

  useEffect(() => {
    if (language === saved) return;
    const controller = new AbortController();
    const settle = (analysis: ZoneAnalysis | null) => {
      if (!controller.signal.aborted) setFetched({ language, analysis });
    };
    analyzeZone(input.request, { signal: controller.signal }).then(
      (fresh) => settle(relocalized(input.analysis, fresh)),
      (error: unknown) => {
        if (!isAbortError(error)) settle(null);
      },
    );
    return () => controller.abort();
  }, [input, saved, language]);

  if (language === saved) return { analysis: input.analysis, from: saved, pending: false, failed: false };
  const found = fetched?.language === language ? fetched : null;
  if (found?.analysis) return { analysis: found.analysis, from: language, pending: false, failed: false };
  return { analysis: input.analysis, from: saved, pending: found === null, failed: found !== null };
}

"use client";

/**
 * 다시 계산(`POST /api/v1/georef/fit`)을 도엽마다 한 번에 하나씩 맡는다. 보낸 것(`plan`)을 답과 함께 두어
 * 고친 뒤에는 오래된 결과로 알 수 있게 한다. 언어가 바뀌면 보냈던 것을 조용히 다시 보내 서버의 문장만 바꾼다.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { fitErrorPoint, fitGeoref, type FitResult, type PixelPair } from "@/lib/api/georef";
import { ApiError, isAbortError } from "@/lib/api";
import type { FitPlan } from "@/lib/georef/plan";
import { currentLanguage, useLanguage, type Language } from "@/lib/i18n/language";

export interface FitEntry {
  /** 보내고 답을 기다리는 것 */
  pending: FitPlan | null;
  /** 마지막으로 성공한 것 */
  done: { plan: FitPlan; result: FitResult; language: Language } | null;
  /** 마지막 시도가 실패했을 때 */
  failure: { plan: FitPlan; error: ApiError | null } | null;
}

export type Fits = Readonly<Record<string, FitEntry>>;

const EMPTY: FitEntry = { pending: null, done: null, failure: null };

export interface UseFits {
  entries: Fits;
  /** 더한 점의 화소(점의 열쇠마다). `old`는 바뀌지 않으므로 한 번 얻으면 계속 쓴다. */
  pixels: Readonly<Record<string, PixelPair>>;
  run(plan: FitPlan): void;
}

/** `onRejected`: 서버가 점 하나를 문제로 가리켰을 때 그 도엽과 점의 열쇠 */
export function useFits(onRejected: (sheet: string, key: string) => void): UseFits {
  const language = useLanguage();
  const [entries, setEntries] = useState<Fits>({});
  const [pixels, setPixels] = useState<Readonly<Record<string, PixelPair>>>({});
  const controllers = useRef(new Map<string, AbortController>());
  const latest = useRef<Fits>(entries);
  const rejected = useRef(onRejected);
  useEffect(() => {
    latest.current = entries;
    rejected.current = onRejected;
  });

  const update = useCallback((sheet: string, change: (entry: FitEntry) => FitEntry) => {
    setEntries((all) => ({ ...all, [sheet]: change(all[sheet] ?? EMPTY) }));
  }, []);

  /** `quiet`: 언어만 바꿔 다시 보낸 것. 실패해도 앞의 답을 그대로 둔다. */
  const send = useCallback(
    function request(plan: FitPlan, quiet: boolean) {
      const { sheet } = plan.body;
      controllers.current.get(sheet)?.abort();
      const controller = new AbortController();
      controllers.current.set(sheet, controller);
      const language = currentLanguage();
      fitGeoref(plan.body, { signal: controller.signal }).then(
        (result) => {
          if (controller.signal.aborted) return;
          const done = { plan, result, language };
          // 말만 바꿔 받은 답은 그 뒤의 실패 알림을 지우지 않는다.
          update(sheet, (entry) => (quiet ? { ...entry, pending: null, done } : { pending: null, failure: null, done }));
          setPixels((all) => ({
            ...all,
            ...Object.fromEntries(plan.keys.map((key, at) => [key, result.points[at]!.pixel])),
          }));
          // 답을 기다리는 사이에 언어를 바꿨으면 문장을 다시 받는다.
          if (currentLanguage() !== language) request(plan, true);
        },
        (error: unknown) => {
          if (controller.signal.aborted || isAbortError(error)) return;
          if (!(error instanceof ApiError)) console.error("다시 계산하지 못했습니다.", error);
          if (quiet) return update(sheet, (entry) => ({ ...entry, pending: null }));
          const known = error instanceof ApiError ? error : null;
          update(sheet, (entry) => ({ ...entry, pending: null, failure: { plan, error: known } }));
          const at = fitErrorPoint(error);
          const key = at === null ? undefined : plan.keys[at];
          if (key !== undefined) rejected.current(sheet, key);
        },
      );
    },
    [update],
  );

  const run = useCallback(
    (plan: FitPlan) => {
      update(plan.body.sheet, (entry) => ({ ...entry, pending: plan, failure: null }));
      send(plan, false);
    },
    [send, update],
  );

  useEffect(() => {
    for (const entry of Object.values(latest.current)) {
      if (entry.done && entry.done.language !== language && !entry.pending) send(entry.done.plan, true);
    }
  }, [language, send]);

  useEffect(() => {
    const running = controllers.current;
    return () => running.forEach((controller) => controller.abort());
  }, []);

  return { entries, pixels, run };
}

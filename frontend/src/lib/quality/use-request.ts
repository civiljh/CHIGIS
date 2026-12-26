"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, isAbortError, type RequestOptions } from "@/lib/api";
import { useLanguage } from "@/lib/i18n/language";

export type Loaded<T> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  /** `error`가 `null`이면 통신 모듈이 만들지 않은 오류다. */
  | { status: "failed"; error: ApiError | null };

/**
 * 화면을 열 때 한 번 받고, 다시 시도할 수 있다. `load`는 바뀌지 않는 함수여야 한다.
 * 언어가 바뀌면 조용히 다시 받는다(받는 동안 앞의 자료를 두고, 받지 못해도 앞의 자료를 둔다).
 */
export function useRequest<T>(load: (options: RequestOptions) => Promise<T>): { state: Loaded<T>; retry: () => void } {
  const [state, setState] = useState<Loaded<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const language = useLanguage();
  /** 앞서 요청한 것. 같은 것을 다시 받으면 언어만 바뀐 것이다. */
  const requested = useRef<{ load: typeof load; attempt: number } | null>(null);

  useEffect(() => {
    const quiet = requested.current?.load === load && requested.current.attempt === attempt;
    requested.current = { load, attempt };
    const controller = new AbortController();
    load({ signal: controller.signal }).then(
      (data) => {
        if (!controller.signal.aborted) setState({ status: "ready", data });
      },
      (error: unknown) => {
        if (controller.signal.aborted || isAbortError(error)) return;
        if (!(error instanceof ApiError)) console.error("자료를 불러오지 못했습니다.", error);
        const failed: Loaded<T> = { status: "failed", error: error instanceof ApiError ? error : null };
        setState((previous) => (quiet && previous.status === "ready" ? previous : failed));
      },
    );
    return () => controller.abort();
  }, [load, attempt, language]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((count) => count + 1);
  }, []);

  return { state, retry };
}

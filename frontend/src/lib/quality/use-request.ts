"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, isAbortError, type RequestOptions } from "@/lib/api";

export type Loaded<T> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  /** `error`가 `null`이면 통신 모듈이 만들지 않은 오류다. */
  | { status: "failed"; error: ApiError | null };

/** 화면을 열 때 한 번 받고, 다시 시도할 수 있다. `load`는 바뀌지 않는 함수여야 한다. */
export function useRequest<T>(load: (options: RequestOptions) => Promise<T>): { state: Loaded<T>; retry: () => void } {
  const [state, setState] = useState<Loaded<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    load({ signal: controller.signal }).then(
      (data) => {
        if (!controller.signal.aborted) setState({ status: "ready", data });
      },
      (error: unknown) => {
        if (controller.signal.aborted || isAbortError(error)) return;
        if (!(error instanceof ApiError)) console.error("자료를 불러오지 못했습니다.", error);
        setState({ status: "failed", error: error instanceof ApiError ? error : null });
      },
    );
    return () => controller.abort();
  }, [load, attempt]);

  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((count) => count + 1);
  }, []);

  return { state, retry };
}

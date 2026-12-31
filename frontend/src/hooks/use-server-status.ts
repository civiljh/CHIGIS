import { useCallback, useEffect, useRef, useState } from "react";
import { fetchServerStatus, HEALTH_WAITING_AFTER_MS, HEALTH_WAKE_TIMEOUT_MS, type ServerStatus } from "@/lib/health";

export type ServerStatusView = { kind: "checking" } | { kind: "waiting" } | ServerStatus;

/**
 * 화면을 열 때 서버 상태를 한 번 조회하고, recheck()로 다시 조회한다. 화면을 떠나면 요청을 중단한다.
 * 쉬던 서버는 요청을 받고 켜지는 데 오래 걸린다. 답이 늦으면 고장이라 하지 않고 "waiting"으로 바꾼 채
 * 같은 요청의 답을 더 기다린다. 연결이 바로 거절되면 바로 연결 안 됨이다.
 */
export function useServerStatus(fetchStatus: typeof fetchServerStatus = fetchServerStatus): {
  status: ServerStatusView;
  recheck: () => void;
} {
  const [status, setStatus] = useState<ServerStatusView>({ kind: "checking" });
  const controllerRef = useRef<AbortController | null>(null);

  const run = useCallback(() => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const waiting = setTimeout(() => setStatus({ kind: "waiting" }), HEALTH_WAITING_AFTER_MS);
    controller.signal.addEventListener("abort", () => clearTimeout(waiting), { once: true });
    void fetchStatus({ signal: controller.signal, timeoutMs: HEALTH_WAKE_TIMEOUT_MS }).then((next) => {
      clearTimeout(waiting);
      if (!controller.signal.aborted) setStatus(next);
    });
  }, [fetchStatus]);

  useEffect(() => {
    run();
    return () => controllerRef.current?.abort();
  }, [run]);

  const recheck = useCallback(() => {
    setStatus({ kind: "checking" });
    run();
  }, [run]);

  return { status, recheck };
}

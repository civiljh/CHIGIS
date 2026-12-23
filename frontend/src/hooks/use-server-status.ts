import { useCallback, useEffect, useRef, useState } from "react";
import { fetchServerStatus, type ServerStatus } from "@/lib/health";

export type ServerStatusView = { kind: "checking" } | ServerStatus;

/** 화면을 열 때 서버 상태를 한 번 조회하고, recheck()로 다시 조회한다. 화면을 떠나면 요청을 중단한다. */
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
    void fetchStatus({ signal: controller.signal }).then((next) => {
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

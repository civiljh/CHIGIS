import { useCallback, useSyncExternalStore } from "react";

/** 도킹 패널을 쓸 수 있는 폭(Tailwind lg와 같다). 이보다 좁으면 패널이 지도 위로 겹쳐 열린다. */
export const DOCKED_QUERY = "(min-width: 1024px)";

/** 지금 한 번 읽는다. 알 수 없으면 fallback */
export function readMediaQuery(query: string, fallback: boolean): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia(query).matches
    : fallback;
}

/**
 * 미디어 쿼리가 맞는지 읽는다. 정적으로 미리 만든 화면(서버)에서는 serverValue를 쓰고,
 * 브라우저에서 실제 값으로 바뀐다.
 */
export function useMediaQuery(query: string, serverValue: boolean): boolean {
  const subscribe = useCallback(
    (notify: () => void) => {
      if (typeof window.matchMedia !== "function") return () => undefined;
      const list = window.matchMedia(query);
      list.addEventListener("change", notify);
      return () => list.removeEventListener("change", notify);
    },
    [query],
  );
  const getSnapshot = useCallback(
    () => (typeof window.matchMedia === "function" ? window.matchMedia(query).matches : serverValue),
    [query, serverValue],
  );
  return useSyncExternalStore(subscribe, getSnapshot, () => serverValue);
}

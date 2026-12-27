"use client";

import { useCallback, useMemo, useSyncExternalStore } from "react";
import { readAddress, type Address } from "@/lib/graph/address";

/**
 * 주소의 `#id=…&to=…`를 읽는다. 뒤로 가기와 링크는 `hashchange`로 안다.
 * `onNavigate`는 화면이 다시 그려지기 전에 부른다(초점을 옮길지 정하는 데 쓴다).
 */
export function useAddress(onNavigate: () => void): Address {
  const subscribe = useCallback(
    (notify: () => void) => {
      // `#`만 바뀐 방문 기록에는 상태가 없다. Next는 그런 기록으로 뒤로 가면 화면을 바꾸지 않아, 지도에서 돌아올 때
      // 주소만 관계 화면이고 보이는 것은 지도가 된다. 이 화면의 상태를 붙여 둔다.
      const screenState: unknown = window.history.state;
      const changed = () => {
        if (!window.history.state && screenState) window.history.replaceState(screenState, "");
        onNavigate();
        notify();
      };
      window.addEventListener("hashchange", changed);
      return () => window.removeEventListener("hashchange", changed);
    },
    [onNavigate],
  );
  const hash = useSyncExternalStore(
    subscribe,
    () => window.location.hash,
    () => "",
  );
  return useMemo(() => readAddress(hash), [hash]);
}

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
      const changed = () => {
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

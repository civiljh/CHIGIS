"use client";

import { useEffect, useState } from "react";
import { flushSync } from "react-dom";

/**
 * 인쇄하는 동안 `true`. 접어 둔 내용까지 종이에 담는 데 쓴다. 브라우저는 `beforeprint` 처리가 끝난 화면을
 * 바로 찍으므로 `flushSync`로 그 안에서 다시 그린다.
 */
export function usePrinting(): boolean {
  const [printing, setPrinting] = useState(false);
  useEffect(() => {
    const start = () => flushSync(() => setPrinting(true));
    const end = () => setPrinting(false);
    window.addEventListener("beforeprint", start);
    window.addEventListener("afterprint", end);
    return () => {
      window.removeEventListener("beforeprint", start);
      window.removeEventListener("afterprint", end);
    };
  }, []);
  return printing;
}

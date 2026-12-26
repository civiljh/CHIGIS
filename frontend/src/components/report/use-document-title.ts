"use client";

import { useLayoutEffect } from "react";

/**
 * 문서 제목(브라우저 탭, PDF의 기본 파일 이름)을 붙인다. Next가 화면이 뜬 뒤에도 화면 메타데이터의 제목(빌드 때의
 * 영어)을 다시 써 넣으므로, 머리 부분이 바뀌면 되돌린다. 화면을 떠날 때 다음 화면의 제목을 덮지 않도록,
 * 화면을 바꾸는 바로 그때 정리되는 레이아웃 효과를 쓴다. 제목이 언어를 따라 바뀌면 다시 붙인다.
 */
export function useDocumentTitle(title: string): void {
  useLayoutEffect(() => {
    const apply = () => {
      if (document.title !== title) document.title = title;
    };
    apply();
    const observer = new MutationObserver(apply);
    observer.observe(document.head, { subtree: true, childList: true, characterData: true });
    return () => observer.disconnect();
  }, [title]);
}

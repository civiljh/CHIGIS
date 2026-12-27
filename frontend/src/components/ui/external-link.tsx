import type { ReactNode } from "react";
import { LINK_CLASS } from "./link-style";

export interface ExternalLinkProps {
  href: string;
  children: ReactNode;
}

/** `/graph/`, `#id=…`처럼 이 사이트 안을 가리키는 주소. `//host`는 바깥이다. */
const isInternal = (href: string): boolean => /^(\/(?!\/)|#|\.)/.test(href);

/** 바깥 사이트를 새 탭에서 여는 링크. 안의 화면은 `InternalLink`를 쓴다. */
export function ExternalLink({ href, children }: ExternalLinkProps) {
  // 안의 화면이 새 탭으로 열리면 창이 늘고 보던 상태가 이어지지 않는다. 시험과 개발 서버에서 드러나게 한다.
  if (process.env.NODE_ENV !== "production" && isInternal(href)) {
    throw new Error(`안의 화면은 InternalLink로 연다: ${href}`);
  }
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={LINK_CLASS}>
      {children}
    </a>
  );
}

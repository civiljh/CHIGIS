import Link from "next/link";
import type { ReactNode } from "react";
import { LINK_CLASS } from "./link-style";

export interface InternalLinkProps {
  href: string;
  children: ReactNode;
}

/**
 * CHIGIS 안의 화면으로 가는 링크. 같은 창에서 열고 문서를 새로 받지 않아, 지도로 돌아오면 보던 그대로다.
 */
export function InternalLink({ href, children }: InternalLinkProps) {
  return (
    <Link href={href} prefetch={false} className={LINK_CLASS}>
      {children}
    </Link>
  );
}

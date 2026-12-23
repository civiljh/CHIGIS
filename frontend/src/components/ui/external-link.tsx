import type { ReactNode } from "react";

export interface ExternalLinkProps {
  href: string;
  children: ReactNode;
}

/** 새 탭에서 여는 링크 */
export function ExternalLink({ href, children }: ExternalLinkProps) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-ink underline decoration-ink-2 underline-offset-2 hover:decoration-ink"
    >
      {children}
    </a>
  );
}

import type { ReactNode } from "react";

export interface SectionProps {
  heading: ReactNode;
  children: ReactNode;
}

/** 패널 안의 제목 있는 묶음 */
export function Section({ heading, children }: SectionProps) {
  return (
    <section className="mt-5 first:mt-0">
      <h3 className="mb-1 text-[14px] font-semibold">{heading}</h3>
      {children}
    </section>
  );
}

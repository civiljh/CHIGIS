import type { ReactNode } from "react";

export interface SectionProps {
  heading: ReactNode;
  /** 제목 단계. 기본은 h3이며, h3 제목 아래에 넣을 때 4를 준다 */
  level?: 3 | 4 | undefined;
  children: ReactNode;
}

/** 패널 안의 제목 있는 묶음 */
export function Section({ heading, level = 3, children }: SectionProps) {
  const Heading = `h${level}` as const;
  return (
    <section className="mt-5 first:mt-0">
      <Heading className="mb-1 text-[14px] font-semibold">{heading}</Heading>
      {children}
    </section>
  );
}

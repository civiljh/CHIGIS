import type { ReactNode } from "react";

interface InfoItemProps {
  title: string;
  headingId?: string;
  children: ReactNode;
}

/** 묶음 안의 항목. `Section`과 같은 모양이며 제목은 h4다. */
export function InfoItem({ title, headingId, children }: InfoItemProps) {
  return (
    <section className="mt-5 first:mt-0">
      <h4 id={headingId} className="m-0 mb-1 text-[14px] font-semibold">
        {title}
      </h4>
      {children}
    </section>
  );
}

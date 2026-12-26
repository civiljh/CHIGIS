import { useId, type ReactNode, type Ref } from "react";

export const PANEL = "mt-3 rounded-[3px] border border-line bg-surface p-3 sm:p-4";

interface PanelProps {
  heading: string;
  /** 고른 항목의 제목(h2) 아래에 놓으면 3이다. */
  level: 2 | 3;
  /** 초점을 옮길 때 제목을 가리킨다. */
  headingRef?: Ref<HTMLHeadingElement>;
  children: ReactNode;
}

export function Panel({ heading, level, headingRef, children }: PanelProps) {
  const headingId = useId();
  const Heading = level === 2 ? "h2" : "h3";
  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <Heading
        id={headingId}
        ref={headingRef}
        tabIndex={headingRef ? -1 : undefined}
        className="m-0 text-[15px] font-semibold"
      >
        {heading}
      </Heading>
      {children}
    </section>
  );
}

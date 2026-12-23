import type { ReactNode } from "react";

export interface DisclosureProps {
  /** 화면에서 하나뿐인 값. 제목과 내용을 잇는 데 쓴다. */
  id: string;
  title: ReactNode;
  /** 접혀 있을 때도 보이는 짧은 요약 */
  summary?: ReactNode;
  /** 주면 버튼을 그 단계의 제목 요소로 감싼다. 화면 낭독기가 제목 목록으로 항목 사이를 옮겨 다닌다. */
  headingLevel?: 3 | 4 | 5;
  open: boolean;
  onToggle: (open: boolean) => void;
  children: ReactNode;
}

/** 접고 펴는 항목. 열림 상태는 쓰는 쪽이 갖는다. 접힌 내용은 `hidden`이라 초점을 받지 않는다. */
export function Disclosure({ id, title, summary, headingLevel, open, onToggle, children }: DisclosureProps) {
  const titleId = `${id}-title`;
  const contentId = `${id}-content`;
  const button = (
    <button
      type="button"
      id={titleId}
      aria-expanded={open}
      aria-controls={contentId}
      onClick={() => onToggle(!open)}
      className="flex min-h-8 w-full cursor-pointer items-center gap-2 py-1.5 text-left hover:bg-surface-2"
    >
      <svg aria-hidden="true" viewBox="0 0 12 12" className={`size-3 shrink-0 text-ink-2 ${open ? "rotate-90" : ""}`}>
        <path d="M4 2.5 8 6 4 9.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      </svg>
      <span className="min-w-0 flex-1 font-medium">{title}</span>{" "}
      {summary !== undefined ? <span className="text-[13px] text-ink-2">{summary}</span> : null}
    </button>
  );
  const Heading = headingLevel === undefined ? null : (`h${headingLevel}` as const);

  return (
    <div id={id} className="border-t border-line first:border-t-0">
      {Heading ? <Heading className="m-0">{button}</Heading> : button}
      <div id={contentId} role="group" aria-labelledby={titleId} hidden={!open} className="pb-2 pl-5">
        {children}
      </div>
    </div>
  );
}

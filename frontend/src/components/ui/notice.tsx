import type { ReactNode } from "react";
import { uiMessages } from "./messages.ko";

export interface NoticeProps {
  tone: "info" | "warn";
  title?: ReactNode;
  children?: ReactNode;
}

const TONES = {
  info: { box: "border-line bg-surface-2 text-ink", mark: uiMessages.noticeInfo },
  warn: { box: "border-warn-ink/40 bg-warn-soft text-warn-ink", mark: uiMessages.noticeWarn },
} as const;

/** 색과 함께 모양(ⓘ, △)과 읽어 주는 표시로 종류를 구별한다. */
export function Notice({ tone, title, children }: NoticeProps) {
  const { box, mark } = TONES[tone];
  return (
    <div role="note" className={`flex gap-2 rounded-[3px] border px-3 py-2 ${box}`}>
      <svg aria-hidden="true" viewBox="0 0 16 16" className="mt-0.5 size-4 shrink-0" fill="none" stroke="currentColor">
        {tone === "warn" ? (
          <path d="M8 2 1.5 13.5h13L8 2Zm0 4.5v3.5m0 1.8v.2" strokeWidth="1.4" strokeLinejoin="round" />
        ) : (
          <path d="M8 1.5a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13Zm0 5.8v4m0-6.3v.2" strokeWidth="1.4" />
        )}
      </svg>
      <div className="min-w-0 flex-1">
        <span className="sr-only">{mark}</span>
        {title !== undefined ? <p className="m-0 font-semibold">{title}</p> : null}
        {children !== undefined ? <div>{children}</div> : null}
      </div>
    </div>
  );
}

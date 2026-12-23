"use client";

import { useId, useState } from "react";
import { reportMessages } from "@/lib/report/messages.ko";
import { ReportSection } from "./report-parts";

const BLANK_LINES = [1, 2, 3, 4, 5];

/**
 * 작성자 의견 칸. 저장하지 않는다. 입력칸은 보이는 높이만 인쇄되므로, 인쇄에는 같은 글을
 * 따로 보이고 비어 있으면 손으로 적을 빈 줄을 둔다.
 */
export function AuthorNote() {
  const [text, setText] = useState("");
  const fieldId = useId();
  return (
    <ReportSection heading={reportMessages.note.heading}>
      <label htmlFor={fieldId} className="block text-[13px] text-ink-2 print:hidden">
        {reportMessages.note.label}
      </label>
      <textarea
        id={fieldId}
        rows={5}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="mt-1 block w-full rounded-[3px] border border-ink-2 bg-surface p-2 text-[14px] print:hidden"
      />
      <div data-part="note-print" className="hidden print:block">
        {text.trim() === "" ? (
          BLANK_LINES.map((line) => <div key={line} data-part="blank-line" className="h-8 border-b border-ink-2" />)
        ) : (
          <p className="m-0 whitespace-pre-wrap">{text}</p>
        )}
      </div>
    </ReportSection>
  );
}

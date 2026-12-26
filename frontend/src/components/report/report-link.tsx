"use client";

import { useEffect, useRef, useState, type MouseEvent } from "react";
import { currentLanguage } from "@/lib/i18n/language";
import { createReportId, reportHref, saveReport } from "@/lib/report/handoff";
import { reportMessages } from "@/lib/report/messages";
import { analysisLanguage } from "@/lib/zone/analysis-language";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { browserStorage } from "@/lib/zone/storage";

const UNPREPARED = "/report/";

/**
 * 새 탭에서 보고서를 여는 링크. 팝업 차단에 걸리지 않게 `<a target="_blank">`로 두고, 누르는 순간에
 * 자료를 저장한 뒤 주소를 단다. 주소는 React 상태로 바꾸지 않는다. 화면을 다시 그린 뒤에 링크를
 * 따라가면 저장한 것과 다른 주소가 열릴 수 있다.
 */
export function ReportLink({ input }: { input: ZoneReportInput }) {
  const link = useRef<HTMLAnchorElement>(null);
  const [failed, setFailed] = useState(false);

  // 분석 결과나 이름이 바뀌면 예전에 단 주소를 지워, 이전 보고서가 열리지 않게 한다.
  useEffect(() => {
    link.current?.setAttribute("href", UNPREPARED);
  }, [input.analysis, input.zone.name]);

  function prepare(anchor: HTMLAnchorElement): boolean {
    const id = createReportId();
    // 화면의 언어가 아니라 분석의 서버 문장을 받은 언어를 적는다(다시 받기 전에 누를 수 있다).
    const language = analysisLanguage(input.analysis) ?? currentLanguage();
    const saved = saveReport(browserStorage(), id, input, new Date().toISOString(), language);
    anchor.setAttribute("href", saved ? reportHref(id) : UNPREPARED);
    setFailed(!saved);
    return saved;
  }

  function open(event: MouseEvent<HTMLAnchorElement>) {
    if (!prepare(event.currentTarget)) event.preventDefault();
  }

  return (
    <div>
      <a
        ref={link}
        href={UNPREPARED}
        target="_blank"
        rel="noopener"
        className="inline-flex h-8 items-center whitespace-nowrap rounded-[3px] border border-line bg-surface px-3 text-[14px] font-medium text-ink hover:bg-surface-2"
        onClick={open}
        onAuxClick={(event) => {
          if (event.button === 1) open(event);
        }}
        // "새 탭에서 열기"는 누름 없이 주소를 쓰므로 메뉴를 열 때 미리 저장한다.
        onContextMenu={(event) => prepare(event.currentTarget)}
      >
        {reportMessages.link.label}
      </a>
      {failed ? (
        <p role="alert" className="m-0 mt-1 text-[13px] text-warn-ink">
          {reportMessages.link.saveFailed}
        </p>
      ) : null}
    </div>
  );
}

"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useSyncExternalStore, type ReactNode } from "react";
import { Button } from "@/components/button";
import { LanguageSwitch } from "@/components/language-switch";
import { Notice } from "@/components/ui";
import { ServerLanguage } from "@/components/zone/server-text";
import { getMeta } from "@/lib/api";
import { useLanguage, type Language } from "@/lib/i18n/language";
import { useRequest } from "@/lib/quality/use-request";
import { documentTitle } from "@/lib/report/content";
import { readReport, reportIdFromHash } from "@/lib/report/handoff";
import { reportMessages } from "@/lib/report/messages";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { browserStorage } from "@/lib/zone/storage";
import { prepareForPrint } from "./print";
import { ReportDocument, type MetaState } from "./report-document";
import { useDocumentTitle } from "./use-document-title";
import { useLocalizedAnalysis } from "./use-localized-analysis";
import { useMapPicture } from "./use-map-picture";

const messages = reportMessages.screen;

function subscribeHash(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}
const readHash = () => window.location.hash;
/** 미리 만든 화면에는 해시가 없다. 해시를 읽기 전에는 불러오는 중으로 둔다. */
const serverHash = () => null;

function BackToMap() {
  return (
    // 보고서를 읽는 동안 지도 화면의 큰 묶음을 미리 받지 않는다.
    <Link href="/" prefetch={false} className="inline-flex min-h-8 items-center text-ink underline underline-offset-2">
      {messages.back}
    </Link>
  );
}

function Plain({ children }: { children: ReactNode }) {
  useDocumentTitle(reportMessages.documentName);
  return (
    <main className="mx-auto max-w-[36rem] px-4 py-10">
      <div className="mb-3 flex justify-end">
        <LanguageSwitch />
      </div>
      {children}
    </main>
  );
}

function Guidance({ heading, body }: { heading: string; body: string }) {
  return (
    <Plain>
      <h1 className="m-0 text-[18px] font-semibold">{heading}</h1>
      <p className="mb-3 mt-2">{body}</p>
      <BackToMap />
    </Plain>
  );
}

/** 분석 정보를 받는다. 출처 표기와 검증 요약에 쓴다. 언어가 바뀌면 다시 받는다(`useRequest`). */
function useMeta(): MetaState {
  const { state } = useRequest(getMeta);
  return useMemo(
    () => (state.status === "ready" ? { status: "ready", meta: state.data } : { status: state.status }),
    [state],
  );
}

function ReportView({ input, createdAt, saved }: { input: ZoneReportInput; createdAt: string; saved: Language }) {
  const language = useLanguage();
  const meta = useMeta();
  const localized = useLocalizedAnalysis(input, saved, language);
  // 지도 그림은 값이 그대로인 저장한 자료로 만든다. 서버 문장만 다른 분석으로 바꾸면 그림을 다시 만들지 않는다.
  const picture = useMapPicture(input, meta, language);
  const shown = useMemo(() => ({ ...input, analysis: localized.analysis }), [input, localized.analysis]);
  const page = useRef<HTMLDivElement>(null);
  // 분석 정보, 지금 언어의 분석, 지도 그림이 모두 정해진 뒤에 인쇄를 연다.
  const settled = meta.status !== "loading" && !localized.pending && picture.status !== "pending";

  useDocumentTitle(documentTitle(createdAt));

  // 단추를 쓰지 않고 인쇄해도 글꼴이 있도록 미리 받는다.
  useEffect(() => {
    if (settled && page.current) void prepareForPrint(page.current);
  }, [settled]);

  async function print() {
    if (!page.current) return;
    await prepareForPrint(page.current);
    window.print();
  }

  return (
    <main className="mx-auto w-full max-w-[210mm] px-2 py-3 sm:px-4 sm:py-6 print:max-w-none print:p-0">
      <div className="mb-3 flex flex-col gap-2 print:hidden">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <BackToMap />
          <div className="ml-auto flex items-center gap-2">
            <LanguageSwitch />
            <Button variant="primary" disabled={!settled} onClick={() => void print()}>
              {messages.print}
            </Button>
          </div>
        </div>
        {!settled ? <p className="m-0 text-[13px] text-ink-2">{messages.preparing}</p> : null}
        {meta.status === "failed" ? <Notice tone="warn">{messages.metaFailed}</Notice> : null}
        <p className="m-0 text-[13px] text-ink-2">{messages.storageNote}</p>
      </div>
      <div ref={page}>
        <ServerLanguage value={localized.from}>
          <ReportDocument
            input={shown}
            createdAt={createdAt}
            meta={meta}
            picture={picture}
            untranslated={localized.failed}
          />
        </ServerLanguage>
      </div>
    </main>
  );
}

export function ReportScreen() {
  // 언어가 바뀌면 이 화면 전체를 다시 그린다(글은 그릴 때 읽는다).
  useLanguage();
  const hash = useSyncExternalStore(subscribeHash, readHash, serverHash);
  const report = useMemo(
    () => (hash === null ? null : readReport(browserStorage(), reportIdFromHash(hash))),
    [hash],
  );

  if (report === null) {
    return (
      <Plain>
        <p className="m-0">{messages.loading}</p>
      </Plain>
    );
  }
  if (report.status === "missing") return <Guidance heading={messages.missingHeading} body={messages.missingBody} />;
  if (report.status === "broken") return <Guidance heading={messages.brokenHeading} body={messages.brokenBody} />;
  // 언어를 적지 않고 저장한 예전 보고서는 한국어다.
  return <ReportView key={hash} input={report.input} createdAt={report.createdAt} saved={report.language ?? "ko"} />;
}

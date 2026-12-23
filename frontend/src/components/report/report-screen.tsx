"use client";

import Link from "next/link";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import { getMeta, isAbortError } from "@/lib/api";
import { documentTitle } from "@/lib/report/content";
import { readReport, reportIdFromHash } from "@/lib/report/handoff";
import { reportMessages } from "@/lib/report/messages.ko";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { browserStorage } from "@/lib/zone/storage";
import { prepareForPrint } from "./print";
import { ReportDocument, type MetaState } from "./report-document";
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
  return <main className="mx-auto max-w-[36rem] px-4 py-10">{children}</main>;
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

/** 분석 정보를 다시 받는다. 출처 표기와 검증 요약에 쓴다. */
function useMeta(): MetaState {
  const [meta, setMeta] = useState<MetaState>({ status: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    getMeta({ signal: controller.signal }).then(
      (data) => setMeta({ status: "ready", meta: data }),
      (error: unknown) => {
        if (!isAbortError(error)) setMeta({ status: "failed" });
      },
    );
    return () => controller.abort();
  }, []);
  return meta;
}

/**
 * 문서 제목(PDF의 기본 파일 이름)을 붙인다. Next가 화면이 뜬 뒤에도 화면 메타데이터의 제목을 다시 써
 * 넣으므로, 머리 부분이 바뀌면 되돌린다. 화면을 떠날 때 다음 화면의 제목을 덮지 않도록, 화면을 바꾸는
 * 바로 그때 정리되는 레이아웃 효과를 쓴다.
 */
function useDocumentTitle(title: string) {
  useLayoutEffect(() => {
    const apply = () => {
      if (document.title !== title) document.title = title;
    };
    apply();
    const observer = new MutationObserver(apply);
    observer.observe(document.head, { subtree: true, childList: true, characterData: true });
    return () => observer.disconnect();
  }, [title]);
}

function ReportView({ input, createdAt }: { input: ZoneReportInput; createdAt: string }) {
  const meta = useMeta();
  const picture = useMapPicture(input, meta);
  const page = useRef<HTMLDivElement>(null);
  // 분석 정보와 지도 그림이 모두 정해진 뒤에 인쇄를 연다.
  const settled = meta.status !== "loading" && picture.status !== "pending";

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
          <Button variant="primary" disabled={!settled} onClick={() => void print()}>
            {messages.print}
          </Button>
        </div>
        {!settled ? <p className="m-0 text-[13px] text-ink-2">{messages.preparing}</p> : null}
        {meta.status === "failed" ? <Notice tone="warn">{messages.metaFailed}</Notice> : null}
        <p className="m-0 text-[13px] text-ink-2">{messages.storageNote}</p>
      </div>
      <div ref={page}>
        <ReportDocument input={input} createdAt={createdAt} meta={meta} picture={picture} />
      </div>
    </main>
  );
}

export function ReportScreen() {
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
  return <ReportView key={hash} input={report.input} createdAt={report.createdAt} />;
}

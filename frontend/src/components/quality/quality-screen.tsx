"use client";

import Link from "next/link";
import { useId, useState, type ReactNode } from "react";
import { LanguageSwitch } from "@/components/language-switch";
import { useDocumentTitle } from "@/components/report/use-document-title";
import { getDatasets, getMeta } from "@/lib/api";
import { useLanguage } from "@/lib/i18n/language";
import { datasetSections } from "@/lib/quality/content";
import { qualityMessages as text } from "@/lib/quality/messages";
import { useRequest } from "@/lib/quality/use-request";
import type { Folds } from "./check-list";
import { DatasetDetails } from "./dataset-details";
import { DatasetSummary } from "./dataset-summary";
import { LoadFailed } from "./load-failed";
import { MissingInputs } from "./missing-inputs";
import { usePrinting } from "./use-printing";

const PANEL = "mt-3 rounded-[3px] border border-line bg-surface p-3 sm:p-4 print:border-0 print:p-0";

function Panel({ heading, children }: { heading: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {heading}
      </h2>
      {children}
    </section>
  );
}

function useFolds(printing: boolean): Folds {
  const [choices, setChoices] = useState<Readonly<Record<string, boolean>>>({});
  return {
    // 인쇄할 때는 접어 둔 것도 모두 편다.
    isOpen: (key, initial) => printing || (choices[key] ?? initial),
    set: (key, open) => setChoices((current) => ({ ...current, [key]: open })),
  };
}

/** 자료 목록과 분석 정보는 따로 받는다. 분석 결과가 없어도 자료 목록은 보인다. */
export function QualityScreen() {
  // 언어가 바뀌면 이 화면 전체를 다시 그린다(글은 그릴 때 읽는다).
  useLanguage();
  useDocumentTitle(text.documentTitle);
  const datasets = useRequest(getDatasets);
  const meta = useRequest(getMeta);
  const printing = usePrinting();
  const folds = useFolds(printing);
  const sources = meta.state.status === "ready" ? meta.state.data.sources : null;

  function list() {
    const { state, retry } = datasets;
    if (state.status === "loading") {
      return (
        <Panel heading={text.table.heading}>
          <p role="status" className="m-0 mt-2 text-ink-2">
            {text.loading}
          </p>
        </Panel>
      );
    }
    if (state.status === "failed") {
      return (
        <Panel heading={text.table.heading}>
          <LoadFailed title={text.datasets.failed} error={state.error} retryName={text.datasets.retryName} onRetry={retry} />
        </Panel>
      );
    }
    if (state.data.datasets.length === 0) {
      return (
        <Panel heading={text.table.heading}>
          <p className="m-0 mt-2">{text.datasets.empty}</p>
        </Panel>
      );
    }
    const sections = datasetSections(state.data.datasets, sources);
    return (
      <>
        <Panel heading={text.table.heading}>
          <DatasetSummary sections={sections} printing={printing} />
        </Panel>
        <Panel heading={text.details.heading}>
          <DatasetDetails sections={sections} folds={folds} />
        </Panel>
      </>
    );
  }

  return (
    <main className="quality mx-auto w-full max-w-[72rem] px-3 py-4 sm:px-6 sm:py-6 print:max-w-none print:p-0">
      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <Link href="/" prefetch={false} className="inline-flex min-h-8 items-center text-ink underline underline-offset-2">
          {text.back}
        </Link>
        <LanguageSwitch />
      </div>
      <h1 className="m-0 mt-1 text-[18px] font-semibold">{text.title}</h1>
      {text.guide.map((line) => (
        <p key={line} className="m-0 mt-1">
          {line}
        </p>
      ))}
      {list()}
      <Panel heading={text.missing.heading}>
        <MissingInputs meta={meta.state} onRetry={meta.retry} />
      </Panel>
    </main>
  );
}

"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef } from "react";
import { LanguageSwitch } from "@/components/language-switch";
import { LoadFailed } from "@/components/quality/load-failed";
import { useDocumentTitle } from "@/components/report/use-document-title";
import { Notice } from "@/components/ui";
import { getMeta, type Meta } from "@/lib/api";
import { writeAddress } from "@/lib/graph/address";
import { graphMessages as text } from "@/lib/graph/messages";
import { loadGraph, nodeOf, type GraphIndex } from "@/lib/graph/model";
import { useLanguage } from "@/lib/i18n/language";
import { useRequest, type Loaded } from "@/lib/quality/use-request";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";
import { Finder } from "./finder";
import { GraphFooter } from "./graph-footer";
import { Overview } from "./overview";
import { SelectedView } from "./selected-view";
import { useAddress } from "./use-address";

/** 주소가 바뀐 까닭. 초점을 어디로 옮길지 정한다. */
type Cause = "navigate" | "swap" | "clear";

/** 고른 항목에 맞춰 화면을 그리고, 고른 것이 바뀌면 초점을 옮긴다. */
function Explorer({ index, meta }: { index: GraphIndex; meta: Loaded<Meta> }) {
  const language = useLanguage();
  const cause = useRef<Cause | null>(null);
  const markNavigation = useCallback(() => {
    cause.current ??= "navigate";
  }, []);
  const { id, to } = useAddress(markNavigation);
  const node = id === null ? null : nodeOf(index, id);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const pathHeadingRef = useRef<HTMLHeadingElement>(null);
  const pathInputRef = useRef<HTMLInputElement>(null);
  const previous = useRef<{ id: string | null; to: string | null } | null>(null);

  // 처음 열 때는 옮기지 않는다. 고른 항목이 바뀌면 그 제목으로(화면 낭독기가 새 항목을 읽는다),
  // 길의 끝만 바뀌면 길의 제목으로, 길을 지우면 두 번째 항목의 입력으로 옮긴다.
  useEffect(() => {
    const before = previous.current;
    previous.current = { id, to };
    const why = cause.current;
    cause.current = null;
    if (before === null || why === null || why === "swap") return;
    if (why === "clear") pathInputRef.current?.focus();
    else if (before.id !== id) titleRef.current?.focus();
    else if (before.to !== to && to !== null) pathHeadingRef.current?.focus();
  }, [id, to]);

  const swap = () => {
    if (id === null || to === null) return;
    cause.current = "swap";
    window.location.hash = writeAddress(to, id);
  };
  const clear = () => {
    if (id === null) return;
    cause.current = "clear";
    window.location.hash = writeAddress(id);
  };
  const analysisId = meta.status === "ready" ? meta.data.analysis.analysis_id : null;

  return (
    <>
      {language === "en" ? <p className="m-0 mt-1 text-[13px] text-ink-2">{ENGLISH_NOTES.names}</p> : null}
      <div className="mt-3 lg:grid lg:grid-cols-[18rem_minmax(0,1fr)] lg:items-start lg:gap-4">
        <Finder index={index} selectedId={node?.id ?? null} />
        <div className="min-w-0">
          {id !== null && node === null ? (
            <div className="mt-3">
              <Notice tone="warn">{text.unknownItem}</Notice>
            </div>
          ) : null}
          {node ? (
            <SelectedView
              index={index}
              node={node}
              to={to}
              meta={meta}
              titleRef={titleRef}
              pathHeadingRef={pathHeadingRef}
              pathInputRef={pathInputRef}
              onSwap={swap}
              onClear={clear}
            />
          ) : (
            <Overview index={index} />
          )}
        </div>
      </div>
      <GraphFooter index={index} analysisId={analysisId} />
    </>
  );
}

export function GraphScreen() {
  // 언어가 바뀌면 이 화면 전체를 다시 그린다(글은 그릴 때 읽는다).
  useLanguage();
  useDocumentTitle(text.documentTitle);
  const graph = useRequest(loadGraph);
  const meta = useRequest(getMeta);

  function content() {
    const { state, retry } = graph;
    if (state.status === "loading") {
      return (
        <p role="status" className="m-0 mt-3 text-ink-2">
          {text.loading}
        </p>
      );
    }
    if (state.status === "failed") {
      return <LoadFailed title={text.failed} error={state.error} retryName={text.retryName} onRetry={retry} />;
    }
    if (!state.data.available) {
      return (
        <div className="mt-3">
          <Notice tone="info">
            <p className="m-0">
              {text.notMade.before}
              <code className="rounded-[3px] bg-surface px-1">{text.notMade.command}</code>
              {text.notMade.after}
            </p>
          </Notice>
        </div>
      );
    }
    return <Explorer index={state.data.index} meta={meta.state} />;
  }

  return (
    <main className="mx-auto w-full max-w-[80rem] px-3 py-4 sm:px-6 sm:py-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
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
      {content()}
    </main>
  );
}

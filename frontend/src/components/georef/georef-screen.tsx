"use client";

/** `/georef/`: 1936년 지형도를 맞추는 두 방법의 비교와 기준점 고치기. 결과가 없거나 받지 못하면 그렇게 알린다. */
import Link from "next/link";
import { LanguageSwitch } from "@/components/language-switch";
import { LoadFailed } from "@/components/quality/load-failed";
import { useDocumentTitle } from "@/components/report/use-document-title";
import { Notice } from "@/components/ui";
import { getGeoref } from "@/lib/api/georef";
import { georefMessages as text } from "@/lib/georef/messages";
import { useLanguage } from "@/lib/i18n/language";
import { useRequest } from "@/lib/quality/use-request";
import type { LoadedMapLibre } from "./georef-map";
import { GeorefWorkbench } from "./georef-workbench";

function Header() {
  return (
    <header>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link href="/" prefetch={false} className="inline-flex min-h-8 items-center text-ink underline underline-offset-2">
          {text.back}
        </Link>
        <LanguageSwitch />
      </div>
      <h1 className="m-0 mt-1 text-[18px] font-semibold">{text.title}</h1>
    </header>
  );
}

interface GeorefScreenProps {
  /** 시험에서 지도 구성요소를 바꿔 넣는다. */
  loadMaplibre?: () => Promise<LoadedMapLibre>;
}

export function GeorefScreen({ loadMaplibre }: GeorefScreenProps) {
  // 언어가 바뀌면 이 화면 전체를 다시 그린다(글은 그릴 때 읽는다).
  useLanguage();
  useDocumentTitle(text.documentTitle);
  const { state, retry } = useRequest(getGeoref);
  const header = <Header />;

  if (state.status === "ready" && state.data.result) {
    return <GeorefWorkbench result={state.data.result} header={header} loadMaplibre={loadMaplibre} />;
  }

  return (
    <main className="mx-auto w-full max-w-[40rem] px-3 py-4 sm:px-6 sm:py-6">
      {header}
      <p className="m-0 mt-1">{text.guide}</p>
      {state.status === "loading" ? (
        <p role="status" className="m-0 mt-3 text-ink-2">
          {text.loading}
        </p>
      ) : state.status === "failed" ? (
        <LoadFailed title={text.failed} error={state.error} retryName={text.retryName} onRetry={retry} />
      ) : (
        <div className="mt-3">
          <Notice tone="info">
            <p className="m-0">
              {text.notMade.before}
              <code className="rounded-[3px] bg-surface px-1">{text.notMade.command}</code>
              {text.notMade.after}
            </p>
          </Notice>
        </div>
      )}
    </main>
  );
}

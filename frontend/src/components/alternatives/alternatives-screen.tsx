"use client";

/**
 * 개발 대안 비교 화면(`/alternatives/`). 구역과 조건을 묶은 대안을 계획에 담아 나란히 본다(ADR-0019).
 * 계획은 이 브라우저에만 두며 순위, 합계 점수, 추천은 없다. 지도 화면의 저장소는 읽기만 한다.
 */
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/button";
import { LoadFailed } from "@/components/quality/load-failed";
import { usePrinting } from "@/components/quality/use-printing";
import { useDocumentTitle } from "@/components/report/use-document-title";
import type { LoadedMapLibre } from "@/components/screen-map/screen-map";
import { ScreenHeader } from "@/components/screens/screen-header";
import { Notice } from "@/components/ui";
import { foreignLang } from "@/components/zone/server-text";
import { buildTable, statusLine, type TableColumn } from "@/lib/alternatives/content";
import { examplePlan } from "@/lib/alternatives/example";
import { PLAN_MIME_TYPE, planFile, readPlanFile } from "@/lib/alternatives/file";
import { knownState, needsAnalysis } from "@/lib/alternatives/input";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { MAX_ALTERNATIVES, MAX_PLANS, type Alternative, type Plan, type PlanVersion } from "@/lib/alternatives/model";
import {
  addAlternative,
  createAlternative,
  createPlan,
  duplicateAlternative,
  newId,
  nextAlternativeName,
  nextPlanName,
  removeAlternative,
  restoreVersion,
  saveVersion,
  setBaseline,
  updateAlternative,
} from "@/lib/alternatives/operations";
import { failureSentence, useAlternativeStore, type AlternativeFailure } from "@/lib/alternatives/store";
import { getMeta, type Meta } from "@/lib/api";
import { compareMessages } from "@/lib/compare/messages";
import { formatDate, formatDateTime } from "@/lib/format";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { loadHeritageNames, useHeritageNamesStore } from "@/lib/map/heritage-names";
import { useRequest, type Loaded } from "@/lib/quality/use-request";
import { sourceEntries } from "@/lib/report/content";
import { downloadFile } from "@/lib/zone/geojson/download";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";
import { DATA_STATUS_LABELS } from "@/lib/zone/messages";
import { newZoneId, type ZoneRecord } from "@/lib/zone/record";
import { useZoneStore } from "@/lib/zone/store";
import { AlternativesMap } from "./alternatives-map";
import { AnalysisBar } from "./analysis-bar";
import { ComparisonTable, type ColumnHead } from "./comparison-table";
import { Confirm } from "./confirm";
import { EditDialog } from "./edit-dialog";
import { PlanSection, UnreadablePlans, type PlanImportFailure } from "./plan-section";
import { VersionPanel } from "./version-panel";
import { ZoneChooser } from "./zone-chooser";

/**
 * 누른 단추가 사라질 때 다음에 초점을 둘 곳. `data-focus`로 찾고, 다시 그린 뒤에 옮긴다.
 * `onlyIfLost`면 사용자가 다른 곳으로 옮겨 갔을 때는 그대로 둔다.
 */
function useFocusLater(): (key: string, onlyIfLost?: boolean) => void {
  const [target, setTarget] = useState<{ key: string; onlyIfLost: boolean } | null>(null);
  useEffect(() => {
    if (!target) return;
    if (target.onlyIfLost && document.activeElement !== null && document.activeElement !== document.body) return;
    const found = [...document.querySelectorAll<HTMLElement>("[data-focus]")].find(
      (element) => element.dataset["focus"] === target.key,
    );
    // 사용자가 누르지 않은 이동은 화면을 끌고 가지 않는다.
    found?.focus({ preventScroll: target.onlyIfLost });
  }, [target]);
  return useCallback((key: string, onlyIfLost = false) => setTarget({ key, onlyIfLost }), []);
}

/**
 * 분석 정보를 다시 받으면 누른 "다시 시도" 단추가 사라지므로, 받는 자리에 초점을 둔다. 받았으면 분석 단추로
 * 옮긴다. 그사이 사용자가 다른 곳으로 옮겼으면 그대로 둔다.
 */
function useMetaRetry(status: Loaded<Meta>["status"], retry: () => void) {
  const box = useRef<HTMLDivElement>(null);
  const retried = useRef(false);
  useEffect(() => {
    if (!retried.current || status === "loading") return;
    retried.current = false;
    if (status !== "ready" || document.activeElement !== box.current) return;
    document.querySelector<HTMLElement>('[data-focus="analyze"]')?.focus({ preventScroll: true });
  }, [status]);
  const run = useCallback(() => {
    retried.current = true;
    box.current?.focus({ preventScroll: true });
    retry();
  }, [retry]);
  return { boxRef: box, run };
}

/** 계획 하나 안의 지금 대안 */
const alternativeOf = (plan: Plan, id: string) => plan.alternatives.find((item) => item.id === id);

/** 버전의 열 머리글: 그 결과를 언제 어느 분석으로 냈는지 */
function recordNotes(alternative: Alternative, version: PlanVersion): string[] {
  const { result } = alternative;
  const when = result
    ? text.versions.analyzed(result.digest.analysisId, formatDateTime(result.digest.analyzedAt))
    : text.status.none;
  return version.fromFile ? [when, text.versions.fromFile] : [when];
}

/** 분석을 거절한 까닭 */
function FailureBox({ failure, alternative }: { failure: AlternativeFailure; alternative: Alternative }) {
  const language = useLanguage();
  const zone = alternative.zones.find((item) => item.id === failure.zoneId);
  const sentence = failureSentence(failure);
  return (
    <div className="mt-1 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-2 py-1 text-[13px] text-warn-ink wrap-anywhere">
      <p className="m-0 font-semibold">{text.analyze.failedTitle}</p>
      {zone ? <p className="m-0">{mixedText(text.analyze.failedZone(zone.name), language)}</p> : null}
      <p className="m-0" lang={foreignLang(sentence, language)}>
        {sentence}
      </p>
      {failure.reason ? (
        <p className="m-0" lang={foreignLang(failure.reason, language)}>
          {failure.reason}
        </p>
      ) : null}
    </div>
  );
}

/** 표에 적은 결과의 분석 ID와 날짜, 자료 출처 */
function Footnote({
  columns,
  meta,
  showRecordLine,
  baselineName,
}: {
  columns: readonly TableColumn[];
  meta: Meta | null;
  /** 버전을 볼 때는 분석 ID와 때가 열 머리글에 있다. */
  showRecordLine: boolean;
  baselineName: string | null;
}) {
  const language = useLanguage();
  const digests = columns.flatMap((column) => (column.result ? [column.result.digest] : []));
  const ids = [...new Set(digests.map((digest) => digest.analysisId))];
  const dates = [...new Set(digests.map((digest) => formatDate(digest.analyzedAt)))];
  const sourceIds = [...new Set(digests.flatMap((digest) => digest.sourceIds))];
  const lines = meta
    ? sourceEntries(sourceIds, meta.sources).flatMap((source) =>
        source.attribution.length > 0 ? source.attribution : [source.title],
      )
    : sourceIds;
  // 앞에 "자료 출처:"를 적으므로 줄마다 앞의 "출처: "(영어 "Source: ")만 뗀다. 나머지 글은 원문 그대로다.
  const sources = [...new Set(lines.map((line) => line.replace(/^(?:출처|Source): /, "")))];
  return (
    <div className="mt-3 text-[13px] print:text-[11px]">
      {baselineName !== null ? (
        <p className="m-0">{mixedText(text.table.diffNote(baselineName), language)}</p>
      ) : null}
      <p className="m-0 mt-1 font-medium">{text.table.footnote}</p>
      {showRecordLine && digests.length > 0 ? (
        <p className="m-0 mt-1 text-ink-2">
          {compareMessages.analysisId(ids.join(", "))} ·{" "}
          {mixedText(compareMessages.analyzedOn(dates.join(" · ")), language)}
        </p>
      ) : null}
      {sources.length > 0 ? (
        <p className="m-0 mt-1 text-ink-2 wrap-anywhere">
          {text.table.sources}: {mixedText(sources.join(" · "), language)}
        </p>
      ) : null}
    </div>
  );
}

interface AlternativesScreenProps {
  loadMaplibre?: (() => Promise<LoadedMapLibre>) | undefined;
}

export function AlternativesScreen({ loadMaplibre }: AlternativesScreenProps) {
  // 언어가 바뀌면 이 화면 전체를 다시 그린다(글은 그릴 때 읽는다).
  const language = useLanguage();
  useDocumentTitle(text.documentTitle);
  const meta = useRequest(getMeta);
  const { boxRef: metaBoxRef, run: retryMeta } = useMetaRetry(meta.state.status, meta.retry);
  const printing = usePrinting();
  const focusLater = useFocusLater();

  const loaded = useAlternativeStore((state) => state.loaded);
  const available = useAlternativeStore((state) => state.available);
  const plans = useAlternativeStore((state) => state.plans);
  const unreadable = useAlternativeStore((state) => state.unreadable);
  const currentId = useAlternativeStore((state) => state.currentId);
  const unsaved = useAlternativeStore((state) => state.unsaved);
  const viewingVersionId = useAlternativeStore((state) => state.viewingVersionId);
  const run = useAlternativeStore((state) => state.run);
  const outcome = useAlternativeStore((state) => state.outcome);
  const failures = useAlternativeStore((state) => state.failures);
  const mapZones = useZoneStore((state) => state.zones);
  const heritageNames = useHeritageNamesStore((state) => state.names);

  // 정적 내보내기의 첫 그림은 저장한 값을 모르므로, 화면에 붙은 뒤에 읽는다.
  useEffect(() => {
    useAlternativeStore.getState().load();
    useZoneStore.getState().load();
  }, []);

  const [chosenId, setChosenId] = useState<string | null>(null);
  const [chooser, setChooser] = useState<"plan" | "alternative" | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [removingId, setRemovingId] = useState<string | null>(null);
  /** 방금 한 일. 문장은 그릴 때 지금 언어로 만든다. */
  const [notice, setNotice] = useState<(() => string) | null>(null);
  const [importFailure, setImportFailure] = useState<PlanImportFailure | null>(null);
  const [exportFailed, setExportFailed] = useState(false);

  const plan = plans.find((item) => item.id === currentId) ?? null;
  const viewed = plan?.versions.find((item) => item.id === viewingVersionId) ?? null;
  const alternatives = viewed ? viewed.alternatives : (plan?.alternatives ?? []);
  const baselineId = viewed ? viewed.baselineId : (plan?.baselineId ?? null);
  const chosen =
    alternatives.find((item) => item.id === chosenId) ??
    alternatives.find((item) => item.id === baselineId) ??
    alternatives[0] ??
    null;

  const metaData = meta.state.status === "ready" ? meta.state.data : null;
  const analysisId = metaData?.analysis.analysis_id ?? null;
  const states = alternatives.map((item) => (viewed ? null : knownState(item, analysisId)));
  const columns: TableColumn[] = alternatives.map((item, index) => ({
    id: item.id,
    name: item.name,
    zones: item.zones,
    buffer: item.buffer,
    // 버전은 그때의 기록을, 지금 계획은 지금 값인 결과만 보인다.
    result: viewed || states[index] === "current" ? item.result : null,
    baseline: item.id === baselineId,
  }));
  const table = buildTable(columns, { language, heritageNames });
  const heads: ColumnHead[] = alternatives.map((item, index) => {
    const state = states[index];
    const status = viewed || !state ? null : statusLine(item, state);
    return {
      id: item.id,
      name: item.name,
      baseline: item.id === baselineId,
      chosen: item.id === chosen?.id,
      notes: viewed ? recordNotes(item, viewed) : status ? [status] : [],
    };
  });

  const hasNames = table.hasHeritageNames;
  useEffect(() => {
    if (language === "en" && hasNames) void loadHeritageNames();
  }, [language, hasNames]);

  const toSend =
    analysisId === null || !plan ? null : plan.alternatives.filter((item) => needsAnalysis(item, analysisId)).length;
  const editing = !viewed && plan && editingId !== null ? alternativeOf(plan, editingId) : undefined;
  const full = (plan?.alternatives.length ?? 0) >= MAX_ALTERNATIVES;

  const store = useAlternativeStore.getState;
  const change = (next: (current: Plan) => Plan) => plan && store().updatePlan(plan.id, next);

  async function analyze() {
    if (analysisId === null) return;
    setNotice(null);
    await store().analyze(analysisId, meta.retry);
    // 누른 단추(그만두기, 다시 시도)가 사라져 초점을 잃었으면 분석 단추로 옮긴다.
    focusLater("analyze", true);
  }

  function stop() {
    store().stop();
    focusLater("analyze");
  }

  function createPlanFrom(records: ZoneRecord[]) {
    const name = nextPlanName(plans);
    const alternative = createAlternative(records, nextAlternativeName([]));
    setChooser(null);
    if (!store().addPlan(createPlan(name, alternative, new Date()))) {
      setNotice(() => () => text.plan.full);
      return;
    }
    setChosenId(alternative.id);
    setNotice(() => () => text.plan.created(name));
    focusLater(`column:${alternative.id}`);
  }

  function openExample() {
    const example = examplePlan(
      (kind) => (kind === "zone" ? newZoneId() : newId(kind === "plan" ? "p" : "a")),
      new Date(),
    );
    setChooser(null);
    if (!store().addPlan(example)) {
      setNotice(() => () => text.plan.full);
      return;
    }
    setChosenId(example.baselineId);
    setNotice(() => () => text.example.opened);
    focusLater("analyze");
  }

  function addAlternativeFrom(records: ZoneRecord[]) {
    if (!plan) return;
    const name = nextAlternativeName(plan.alternatives);
    const alternative = createAlternative(records, name);
    change((current) => addAlternative(current, alternative));
    setChooser(null);
    setChosenId(alternative.id);
    setNotice(() => () => text.alternative.added(name));
    focusLater(`column:${alternative.id}`);
  }

  function duplicate(id: string) {
    if (!plan || full) return;
    const name = nextAlternativeName(plan.alternatives);
    let copy: string | null = null;
    change((current) => {
      const duplicated = duplicateAlternative(current, id, name);
      copy = duplicated.id;
      return duplicated.plan;
    });
    if (copy === null) return;
    setChosenId(copy);
    setNotice(() => () => text.alternative.added(name));
    focusLater(`column:${copy}`);
  }

  function remove(alternative: Alternative) {
    if (!plan) return;
    const index = plan.alternatives.findIndex((item) => item.id === alternative.id);
    const others = plan.alternatives.filter((item) => item.id !== alternative.id);
    change((current) => removeAlternative(current, alternative.id));
    setRemovingId(null);
    setNotice(() => () => text.alternative.removed(alternative.name));
    const next = others[Math.min(index, others.length - 1)];
    // 보던 대안을 지우면 옆의 대안을 본다(좁은 화면은 보는 대안의 머리글만 있다).
    if (next && alternative.id === chosen?.id) setChosenId(next.id);
    focusLater(next ? `column:${next.id}` : "empty-plan");
  }

  function saveAsVersion(name: string) {
    const current = new Set(
      alternatives.filter((_, index) => states[index] === "current" || states[index] === "unknown").map((item) => item.id),
    );
    change((value) => saveVersion(value, { name, now: new Date(), current }));
    setNotice(() => () => text.versions.saved(name));
    focusLater("save-version");
  }

  function restore(versionId: string) {
    const version = plan?.versions.find((item) => item.id === versionId);
    if (!version) return;
    change((value) => restoreVersion(value, versionId));
    store().view(null);
    setNotice(() => () => text.versions.restored(version.name));
    focusLater(`version:${versionId}`);
  }

  function exportPlan() {
    if (!plan) return;
    try {
      const file = planFile(plan, new Date());
      downloadFile(file.text, file.name, PLAN_MIME_TYPE);
      setExportFailed(false);
    } catch {
      // 오류 문장에는 좌표가 있을 수 있어 남기지 않는다.
      setExportFailed(true);
    }
  }

  async function importPlan(file: File) {
    setImportFailure(null);
    setNotice(null);
    if (store().plans.length >= MAX_PLANS) {
      setImportFailure({ reason: "full" });
      return;
    }
    const result = await readPlanFile(file, new Date());
    if (!result.ok) {
      setImportFailure(result);
      return;
    }
    if (!store().addPlan(result.plan)) {
      setImportFailure({ reason: "full" });
      return;
    }
    const { name } = result.plan;
    setNotice(() => () => text.plan.imported(name));
  }

  function removeCurrentPlan() {
    if (!plan) return;
    const { id, name } = plan;
    store().removePlan(id);
    setNotice(() => () => text.plan.removed(name));
    focusLater(plans.length > 1 ? "new-plan" : "import");
  }

  function actions(id: string): ReactNode {
    const alternative = plan ? alternativeOf(plan, id) : undefined;
    if (!alternative) return null;
    const failure = failures[id];
    const named = (action: string) => text.alternative.buttonName(action, alternative.name);
    return (
      <>
        <div className="flex flex-wrap gap-1">
          <Button data-focus={`edit:${id}`} aria-label={named(text.alternative.edit)} onClick={() => setEditingId(id)}>
            {text.alternative.edit}
          </Button>
          <Button
            aria-label={named(text.alternative.duplicate)}
            aria-disabled={full || undefined}
            className="aria-disabled:cursor-not-allowed aria-disabled:opacity-70"
            onClick={() => duplicate(id)}
          >
            {text.alternative.duplicate}
          </Button>
          {id !== baselineId ? (
            <Button
              aria-label={named(text.alternative.setBaseline)}
              onClick={() => {
                change((current) => setBaseline(current, id));
                // 보던 대안이 기준안이 되어도 그대로 본다.
                if (id === chosen?.id) setChosenId(id);
                focusLater(`column:${id}`);
              }}
            >
              {text.alternative.setBaseline}
            </Button>
          ) : null}
          <Button aria-label={named(text.alternative.remove)} onClick={() => setRemovingId(id)}>
            {text.alternative.remove}
          </Button>
        </div>
        {removingId === id ? (
          <Confirm
            message={text.alternative.removeConfirm(alternative.name)}
            confirmLabel={text.alternative.confirmRemove}
            cancelLabel={text.alternative.cancel}
            onConfirm={() => remove(alternative)}
            onCancel={() => setRemovingId(null)}
          />
        ) : null}
        {failure ? <FailureBox failure={failure} alternative={alternative} /> : null}
      </>
    );
  }

  function metaState() {
    if (meta.state.status === "loading") {
      return (
        <p role="status" className="m-0 mt-2 text-ink-2 print:hidden">
          {text.meta.loading}
        </p>
      );
    }
    if (meta.state.status === "failed") {
      return (
        <div className="print:hidden">
          <LoadFailed
            title={text.meta.failed}
            error={meta.state.error}
            retryName={text.meta.retryName}
            onRetry={retryMeta}
          />
          <p className="m-0 mt-1">{text.meta.kept}</p>
        </div>
      );
    }
    return null;
  }

  function planBody(current: Plan) {
    const baseline = columns.find((column) => column.baseline);
    const showDiffNote = columns.length >= 2 && baseline?.result;
    const statuses = [...new Set(columns.flatMap((column) => (column.result ? [column.result.digest.dataStatus] : [])))];
    return (
      <>
        {/* 인쇄에는 계획의 이름과 메모를 글로 적는다. */}
        <div className="hidden print:block">
          <p className="m-0 text-[14px] font-semibold">{mixedText(current.name, language)}</p>
          {current.memo ? <p className="m-0 whitespace-pre-wrap">{mixedText(current.memo, language)}</p> : null}
          {viewed ? (
            <p className="m-0">
              {mixedText(viewed.name, language)} · {text.versions.savedAt(formatDateTime(viewed.savedAt))}
            </p>
          ) : null}
        </div>
        {viewed ? (
          <div className="mt-3 flex flex-wrap items-center gap-2 rounded-[3px] border border-line bg-accent-soft px-3 py-2 print:hidden">
            <p role="status" className="m-0 min-w-0 flex-1 basis-64 font-medium">
              {mixedText(text.versions.viewing(viewed.name), language)}
            </p>
            <Button
              data-focus="current-plan"
              onClick={() => {
                store().view(null);
                focusLater(`version:${viewed.id}`);
              }}
            >
              {text.versions.current}
            </Button>
          </div>
        ) : null}
        <div className="mt-3 grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_18rem]">
          {chosen ? (
            <AlternativesMap
              alternatives={alternatives}
              chosenId={chosen.id}
              focusKey={`${viewed?.id ?? ""}:${chosen.id}`}
              meta={metaData}
              onChoose={setChosenId}
              loadMaplibre={loadMaplibre}
            />
          ) : (
            <div />
          )}
          <VersionPanel
            key={current.id}
            versions={current.versions}
            viewingId={viewed?.id ?? null}
            withoutResult={
              states.filter((state) => state !== null && state !== "current" && state !== "unknown").length
            }
            onSave={saveAsVersion}
            onView={(id) => {
              setEditingId(null);
              setRemovingId(null);
              setChooser(null);
              store().view(id);
            }}
            onRestore={restore}
          />
        </div>
        {alternatives.length === 0 && !viewed ? (
          <div className="mt-3 print:hidden">
            <p data-focus="empty-plan" tabIndex={-1} className="m-0">
              {text.plan.empty}
            </p>
            <ZoneChooser zones={mapZones} submitLabel={text.chooser.add} onSubmit={addAlternativeFrom} />
          </div>
        ) : null}
        {alternatives.length > 0 ? (
          <>
            {viewed ? null : (
              <AnalysisBar
                count={toSend}
                // 다른 계획의 분석이 도는 중이어도 진행과 "그만두기"를 보인다(그동안 분석을 누를 수 없다).
                run={run}
                outcome={outcome?.planId === current.id ? outcome : null}
                onAnalyze={() => void analyze()}
                onStop={stop}
                onRetry={() => {
                  focusLater("analyze");
                  void analyze();
                }}
                full={full}
                adding={chooser === "alternative"}
                onAdd={() => setChooser(chooser === "alternative" ? null : "alternative")}
              />
            )}
            {chooser === "alternative" && !viewed ? (
              <div className="print:hidden">
                <ZoneChooser
                  autoFocus
                  zones={mapZones}
                  submitLabel={text.chooser.add}
                  onSubmit={addAlternativeFrom}
                  onCancel={() => {
                    setChooser(null);
                    focusLater("add-alternative");
                  }}
                />
              </div>
            ) : null}
            {table.notices.length > 0 ? (
              <div className="mt-2 flex flex-col gap-1">
                {table.notices.map((sentence) => (
                  <Notice key={sentence} tone="warn">
                    {sentence}
                  </Notice>
                ))}
              </div>
            ) : null}
            {statuses
              .filter((status) => status !== "real")
              .map((status) => (
                <p
                  key={status}
                  className="m-0 mr-1 mt-2 inline-block rounded-[3px] border border-warn-ink/40 bg-warn-soft px-1.5 text-[13px] text-warn-ink"
                >
                  {DATA_STATUS_LABELS[status]}
                </p>
              ))}
            {language === "en" && table.hasHeritageNames ? (
              <p className="m-0 mt-2 text-[13px] text-ink-2">{ENGLISH_NOTES.names}</p>
            ) : null}
            <ComparisonTable
              table={table}
              heads={heads}
              onChoose={setChosenId}
              actions={viewed ? undefined : actions}
              printing={printing}
            />
            <Footnote
              columns={columns}
              meta={metaData}
              showRecordLine={!viewed}
              baselineName={showDiffNote && baseline ? baseline.name : null}
            />
          </>
        ) : null}
      </>
    );
  }

  return (
    <main className="alternatives mx-auto w-full max-w-[80rem] px-3 py-4 sm:px-6 sm:py-6 print:max-w-none print:p-0">
      <ScreenHeader back={text.back} title={text.title} current="/alternatives/" hideLinksInPrint printing={printing} />
      <div className="print:hidden">
        <p className="m-0 mt-1">{text.guide.first}</p>
        <p className="m-0 mt-1">{text.guide.second}</p>
      </div>
      <div ref={metaBoxRef} tabIndex={-1}>
        {metaState()}
      </div>
      {!loaded ? (
        <p role="status" className="m-0 mt-3 text-ink-2">
          {text.loading}
        </p>
      ) : (
        <>
          {!available || unsaved.length > 0 ? (
            <div role="status" className="mt-3 print:hidden">
              <Notice tone="warn">{text.plan.saveFailed}</Notice>
            </div>
          ) : null}
          <UnreadablePlans
            plans={unreadable}
            onRemove={(key) => {
              store().removeUnreadable(key);
              focusLater("import");
            }}
          />
          {plans.length === 0 ? <p className="m-0 mt-3 print:hidden">{text.plan.none}</p> : null}
          {/* 계획이 하나도 없으면 첫 대안 만들기, 예시, 파일 불러오기의 차례다. */}
          {plans.length === 0 ? (
            <div className="print:hidden">
              <ZoneChooser zones={mapZones} submitLabel={text.chooser.first} onSubmit={createPlanFrom} />
            </div>
          ) : null}
          {plans.length === 0 ? (
            <div className="mt-2 rounded-[3px] border border-line bg-surface p-3 print:hidden">
              <p className="m-0">{text.example.intro}</p>
              <Button className="mt-2" onClick={openExample}>
                {text.example.open}
              </Button>
            </div>
          ) : null}
          <PlanSection
            plans={plans}
            plan={plan}
            onSelect={(id) => {
              setChooser(null);
              setRemovingId(null);
              setEditingId(null);
              setNotice(null);
              store().select(id);
            }}
            onNew={() => {
              if (plans.length >= MAX_PLANS) setNotice(() => () => text.plan.full);
              else setChooser(chooser === "plan" ? null : "plan");
            }}
            adding={chooser === "plan"}
            onImport={(file) => void importPlan(file)}
            importFailure={importFailure}
            onExport={exportPlan}
            exportFailed={exportFailed}
            onRemove={removeCurrentPlan}
            onRename={(name) => change((current) => ({ ...current, name }))}
            onMemo={(memo) => change((current) => ({ ...current, memo }))}
          />
          <p role="status" className={notice ? "m-0 mt-2 text-[13px] print:hidden" : "sr-only"}>
            {notice ? mixedText(notice(), language) : ""}
          </p>
          {chooser === "plan" && plans.length > 0 ? (
            <div className="print:hidden">
              <ZoneChooser
                autoFocus
                zones={mapZones}
                submitLabel={text.chooser.create}
                onSubmit={createPlanFrom}
                onCancel={() => {
                  setChooser(null);
                  focusLater("new-plan");
                }}
              />
            </div>
          ) : null}
          {plan ? planBody(plan) : null}
        </>
      )}
      {editing ? (
        <EditDialog
          alternative={editing}
          mapZones={mapZones}
          onChange={(next) => change((current) => updateAlternative(current, editing.id, next))}
          onClose={() => {
            setEditingId(null);
            focusLater(`edit:${editing.id}`);
          }}
        />
      ) : null}
    </main>
  );
}

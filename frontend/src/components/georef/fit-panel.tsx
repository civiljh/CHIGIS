"use client";

/** 고친 기준점으로 다시 계산하고, 일곱 변환을 비교한다. 그림은 바뀌지 않고 지도에는 화살표와 점선만 바뀐다. */
import { useId } from "react";
import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import { foreignLang } from "@/components/zone/server-text";
import { MAX_FIT_POINTS, TRANSFORM_IDS, type GeorefTransform, type TransformId } from "@/lib/api/georef";
import { formatCount } from "@/lib/format";
import { georefMessages as text } from "@/lib/georef/messages";
import type { Planned } from "@/lib/georef/plan";
import type { Language } from "@/lib/i18n/language";
import { qualityMessages } from "@/lib/quality/messages";
import { TransformTable, type TransformRow } from "./transform-table";
import type { FitEntry } from "./use-fits";

interface FitPanelProps {
  /** 고를 수 있는 변환의 이름(결과 파일의 것) */
  transforms: readonly GeorefTransform[];
  transform: TransformId;
  onTransform: (transform: TransformId) => void;
  planned: Planned;
  onRun: () => void;
  entry: FitEntry | undefined;
  /** 마지막 결과가 지금 고친 것에 맞지 않는다. */
  stale: boolean;
  language: Language;
}

/** 결과의 일곱 줄. 쓸 수 없으면 까닭을, 교차검증을 못 했으면 그렇게 적는다. */
function rowsOf(entry: NonNullable<FitEntry["done"]>): readonly TransformRow[] {
  const { result } = entry;
  return result.transforms.map((item) => ({
    id: item.id,
    name: item.name,
    stats: item.usable ? item.cv : null,
    note: item.usable ? text.edit.fit.cvMissing : (item.reason ?? text.transforms.notMeasured),
    marks: [
      item.id === result.best ? text.edit.fit.bestMark : null,
      item.id === result.transform ? text.edit.fit.chosenMark : null,
    ].filter((mark): mark is string => mark !== null),
  }));
}

export function FitPanel({ transforms, transform, onTransform, planned, onRun, entry, stale, language }: FitPanelProps) {
  const headingId = useId();
  const selectId = useId();
  const pending = entry?.pending ?? null;
  const done = entry?.done ?? null;
  const failure = entry?.failure ?? null;
  const failed = failure ? (failure.error?.message ?? qualityMessages.unexpected) : "";
  const best = done?.result.transforms.find((item) => item.id === done.result.best);

  return (
    <section aria-labelledby={headingId} className="mt-3 border-t border-line pt-3">
      <h3 id={headingId} className="m-0 text-[14px] font-semibold">
        {text.edit.fit.heading}
      </h3>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        <div className="flex min-w-0 flex-1 basis-44 flex-col gap-1">
          <label htmlFor={selectId} className="text-[13px] text-ink-2">
            {text.edit.fit.transform}
          </label>
          <select
            id={selectId}
            value={transform}
            onChange={(event) => onTransform(TRANSFORM_IDS.find((id) => id === event.target.value) ?? transform)}
            className="h-8 w-full min-w-0 rounded-[3px] border border-line bg-surface px-2"
          >
            {transforms.map((item) => (
              <option key={item.id} value={item.id} lang={foreignLang(item.name, language)}>
                {item.name}
              </option>
            ))}
          </select>
        </div>
        <Button variant="primary" onClick={onRun} disabled={!planned.ok || pending !== null}>
          {text.edit.fit.run}
        </Button>
      </div>
      <p className="m-0 mt-1 text-[13px] text-ink-2">{text.edit.fit.note}</p>
      <div role="status" className="text-[13px]">
        {!planned.ok ? (
          <p className="m-0 mt-1 text-warn-ink">
            {planned.problem === "none"
              ? text.edit.fit.none
              : text.edit.fit.tooMany(formatCount(planned.count), formatCount(MAX_FIT_POINTS))}
          </p>
        ) : null}
        {pending ? <p className="m-0 mt-1">{text.edit.fit.running}</p> : null}
        {done && !pending && !failure && !stale ? <p className="m-0 mt-1">{text.edit.fit.done}</p> : null}
      </div>

      {failure && !pending ? (
        <div className="mt-2">
          <Notice tone="warn" title={text.edit.fit.failed}>
            <p className="m-0" lang={foreignLang(failed, language)}>
              {failed}
            </p>
            <Button className="mt-2" aria-label={text.edit.fit.retryName} onClick={onRun} disabled={!planned.ok}>
              {text.view.retry}
            </Button>
          </Notice>
        </div>
      ) : null}

      {done ? (
        <div className={`mt-2 ${pending ? "opacity-70" : ""}`}>
          {stale ? (
            <p className="m-0 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-2 py-1 text-[13px] text-warn-ink">
              <strong>{text.edit.fit.stale}</strong> {text.edit.fit.staleNote}
            </p>
          ) : null}
          <TransformTable caption={text.edit.fit.caption} rows={rowsOf(done)} language={language} />
          <p className="m-0 mt-1 text-[13px]">
            {best ? (
              <>
                {text.edit.fit.best}: <strong lang={foreignLang(best.name, language)}>{best.name}</strong>
              </>
            ) : (
              text.edit.fit.noBest
            )}
          </p>
          {stale ? null : <p className="m-0 mt-1 text-[13px] text-ink-2">{text.edit.fit.onMap}</p>}
        </div>
      ) : null}
    </section>
  );
}

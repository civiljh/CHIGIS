"use client";

/**
 * "기준점 고치기": 도엽을 골라 끄고, 옮기고, 두 단계로 더하고, 다시 계산하고, 파일로 내려받는다.
 * 고친 것은 저장하지 않으며 이 화면에만 있다. 처음에는 접혀 있고, 접으면 고치기를 끝낸다(고친 것은 남는다).
 */
import { useEffect, useId, useRef, useState } from "react";
import { Button } from "@/components/button";
import { PANEL } from "@/components/graph/panel";
import type { GeorefResult, LonLatPair, PixelPair, TransformId } from "@/lib/api/georef";
import { formatCount } from "@/lib/format";
import { isPristine, type EditPoint, type SheetEdit } from "@/lib/georef/edit";
import { distanceBetween, lengthOf } from "@/lib/georef/geo";
import { georefMessages as text } from "@/lib/georef/messages";
import type { CurrentFit } from "@/lib/georef/map-data";
import type { Planned } from "@/lib/georef/plan";
import { POINTS_MIME_TYPE, pointsFile, pointsFileName } from "@/lib/georef/points-file";
import type { Language } from "@/lib/i18n/language";
import { downloadFile } from "@/lib/zone/geojson/download";
import { FitPanel } from "./fit-panel";
import { PointTable } from "./point-table";
import type { FitEntry } from "./use-fits";

/** 두 단계로 더하는 중. `old`는 첫 단계에서 고른 옛 지도 위의 자리 */
export interface Adding {
  old: LonLatPair | null;
}

/** 고치는 동안 알리는 말. 글은 그릴 때 만든다(언어를 바꾸면 함께 바뀐다). */
export type EditNotice = { kind: "added" | "selected"; number: number } | { kind: "outside" };

interface EditSectionProps {
  result: GeorefResult;
  language: Language;
  open: boolean;
  onOpen: (open: boolean) => void;
  sheetChoice: string;
  onSheet: (sheet: string) => void;
  /** 고치는 중인 도엽. 고치고 있지 않으면 null */
  edit: SheetEdit | null;
  onStart: () => void;
  onStop: () => void;
  selected: string | null;
  onShow: (key: string) => void;
  onToggle: (key: string) => void;
  onMove: (key: string, target: LonLatPair) => void;
  onRemove: (key: string) => void;
  adding: Adding | null;
  onAddStart: () => void;
  onAddCenter: () => void;
  onAddCancel: () => void;
  notice: EditNotice | null;
  onUndo: () => void;
  onReset: () => void;
  transform: TransformId;
  onTransform: (transform: TransformId) => void;
  planned: Planned | null;
  onRun: () => void;
  entry: FitEntry | undefined;
  stale: boolean;
  /** 지금 고친 것에 맞는 결과. 있으면 목록의 어긋남도 지도처럼 다시 계산한 값이다. */
  currentFit: CurrentFit | null;
  /** 더한 점의 화소(다시 계산한 답에서 얻은 것) */
  pixels: Readonly<Record<string, PixelPair>>;
}

function noticeText(notice: EditNotice | null): string {
  if (!notice) return "";
  if (notice.kind === "outside") return text.edit.add.outsideSheet;
  return notice.kind === "added" ? text.edit.add.done(notice.number) : text.edit.selected(notice.number);
}

/** 지도의 화살표와 같은 어긋남: 결과가 맞으면 다시 계산한 값, 아니면 지금 방식의 값 */
function offsetReader(currentFit: CurrentFit | null): (point: EditPoint) => number | null {
  if (!currentFit) return (point) => distanceBetween(point.target, point.old);
  const residuals = new Map(currentFit.keys.map((key, at) => [key, currentFit.result.points[at]?.residual ?? null] as const));
  return (point) => {
    const residual = point.enabled ? residuals.get(point.key) : null;
    return residual ? lengthOf(residual) : null;
  };
}

/** 내려받기. 더한 점의 화소를 모르면 막고 까닭을 알린다. */
function Download({ edit, pixels }: { edit: SheetEdit; pixels: EditSectionProps["pixels"] }) {
  /** 누른 때의 점 목록. 그 뒤에 고치면 알림을 지운다. */
  const [tried, setTried] = useState<readonly EditPoint[] | null>(null);
  const file = tried === edit.points ? pointsFile(edit, pixels) : null;

  const download = (): void => {
    const made = pointsFile(edit, pixels);
    if (made.text !== null) downloadFile(made.text, pointsFileName(edit.sheet), POINTS_MIME_TYPE);
    setTried(edit.points);
  };

  return (
    <div className="mt-3">
      <Button onClick={download}>{text.edit.download}</Button>
      <div role="status" className="text-[13px]">
        {file && file.text === null ? (
          <div className="mt-1 text-warn-ink">
            <p className="m-0">{text.edit.downloadBlocked}</p>
            {file.missing.some((point) => !point.enabled) ? <p className="m-0">{text.edit.downloadBlockedOff}</p> : null}
          </div>
        ) : null}
        {file && file.text !== null ? <p className="m-0 mt-1">{text.edit.downloaded(pointsFileName(edit.sheet))}</p> : null}
      </div>
    </div>
  );
}

function AddFlow({ adding, onAddStart, onAddCenter, onAddCancel }: Pick<
  EditSectionProps,
  "adding" | "onAddStart" | "onAddCenter" | "onAddCancel"
>) {
  const startRef = useRef<HTMLButtonElement>(null);
  const centerRef = useRef<HTMLButtonElement>(null);
  const wasAdding = useRef(false);

  // 누른 단추가 사라지므로 초점을 옮긴다: 시작하면 "지도 가운데로 정하기"로, 끝나면 "기준점 더하기"로.
  // 좁은 화면에서는 지도를 보이게 옮긴 뒤이므로 화면은 스크롤하지 않는다.
  useEffect(() => {
    if (!wasAdding.current && adding) centerRef.current?.focus({ preventScroll: true });
    else if (wasAdding.current && !adding && (!document.activeElement || document.activeElement === document.body)) {
      startRef.current?.focus({ preventScroll: true });
    }
    wasAdding.current = adding !== null;
  }, [adding]);

  return (
    <div className="mt-2">
      {adding ? (
        <div className="rounded-[3px] border border-accent bg-accent-soft p-2">
          <p role="status" className="m-0 font-medium">
            {adding.old === null ? text.edit.add.stepOne : text.edit.add.stepTwo}
          </p>
          <div className="mt-1 flex flex-wrap gap-2">
            <Button ref={centerRef} variant="primary" onClick={onAddCenter}>
              {text.edit.add.useCenter}
            </Button>
            <Button onClick={onAddCancel}>{text.edit.add.cancel}</Button>
          </div>
        </div>
      ) : (
        <Button ref={startRef} onClick={onAddStart}>
          {text.edit.add.start}
        </Button>
      )}
    </div>
  );
}

export function EditSection(props: EditSectionProps) {
  const { result, language, open, onOpen, sheetChoice, onSheet, edit, currentFit } = props;
  const headingId = useId();
  const contentId = useId();
  const selectId = useId();
  const on = edit ? edit.points.filter((point) => point.enabled).length : 0;

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 className="m-0 text-[15px] font-semibold">
        <button
          type="button"
          id={headingId}
          aria-expanded={open}
          aria-controls={contentId}
          onClick={() => onOpen(!open)}
          className="flex min-h-8 w-full cursor-pointer items-center gap-2 text-left hover:bg-surface-2"
        >
          <svg aria-hidden="true" viewBox="0 0 12 12" className={`size-3 shrink-0 text-ink-2 ${open ? "rotate-90" : ""}`}>
            <path d="M4 2.5 8 6 4 9.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
          </svg>
          {text.edit.heading}
        </button>
      </h2>
      <div id={contentId} hidden={!open} className="mt-1">
        <p className="m-0 text-[13px] text-ink-2">{text.edit.intro}</p>
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <div className="flex min-w-0 flex-1 basis-44 flex-col gap-1">
            <label htmlFor={selectId} className="text-[13px] text-ink-2">
              {text.edit.sheet}
            </label>
            <select
              id={selectId}
              value={sheetChoice}
              onChange={(event) => onSheet(event.target.value)}
              className="h-8 w-full min-w-0 rounded-[3px] border border-line bg-surface px-2"
            >
              {result.sheets.map((sheet) => (
                <option key={sheet.id} value={sheet.id} lang={language === "ko" ? undefined : "ko"}>
                  {text.map.sheetName(sheet.name_ko, sheet.name)}
                </option>
              ))}
            </select>
          </div>
          <Button variant={edit ? "secondary" : "primary"} onClick={edit ? props.onStop : props.onStart}>
            {edit ? text.edit.stop : text.edit.start}
          </Button>
        </div>

        {edit ? (
          <>
            <p className="m-0 mt-2 text-[13px]">{text.edit.counts(formatCount(on), formatCount(edit.points.length))}</p>
            <AddFlow {...props} />
            <p role="status" className="m-0 mt-1 text-[13px]">
              {noticeText(props.notice)}
            </p>
            <div className="mt-2">
              <PointTable
                edit={edit}
                offsetOf={offsetReader(currentFit)}
                offsetLabel={currentFit ? text.edit.offsetFit : text.edit.offset}
                selected={props.selected}
                onToggle={props.onToggle}
                onShow={props.onShow}
                onMove={props.onMove}
                onRemove={props.onRemove}
              />
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button onClick={props.onUndo} disabled={edit.past.length === 0}>
                {text.edit.undo}
              </Button>
              <Button onClick={props.onReset} disabled={isPristine(edit)}>
                {text.edit.reset}
              </Button>
            </div>
            {props.planned ? (
              <FitPanel
                transforms={result.transforms}
                transform={props.transform}
                onTransform={props.onTransform}
                planned={props.planned}
                onRun={props.onRun}
                entry={props.entry}
                stale={props.stale}
                language={language}
              />
            ) : null}
            <Download key={edit.sheet} edit={edit} pixels={props.pixels} />
          </>
        ) : null}
        <p className="m-0 mt-2 text-[13px] text-ink-2">{text.edit.keep}</p>
      </div>
    </section>
  );
}

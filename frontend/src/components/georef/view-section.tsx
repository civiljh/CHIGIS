"use client";

/** "보기": 맞춤 방법, 지도에 보일 것, 옛 지도 그림의 상태, 범례 */
import { useId } from "react";
import { Button } from "@/components/button";
import { PANEL } from "@/components/graph/panel";
import { georefMessages as text } from "@/lib/georef/messages";
import type { View } from "@/lib/georef/map-data";
import { Legend } from "./legend";

export interface Toggles {
  picture: boolean;
  /** 0–1 */
  opacity: number;
  arrows: boolean;
  errorMap: boolean;
  summits: boolean;
}

/** 지금 방식 그림의 상태. ready면 알릴 것이 없다. */
export type PictureState =
  | { kind: "ready" }
  | { kind: "loading" }
  | { kind: "absent" }
  | { kind: "failed"; message: string; lang: string | undefined };

interface ViewSectionProps {
  view: View;
  onView: (view: View) => void;
  editing: boolean;
  toggles: Toggles;
  onToggles: (toggles: Toggles) => void;
  currentPicture: PictureState;
  onRetryPicture: () => void;
  /** 옛 지도 타일을 받지 못했다. */
  tileFailed: boolean;
  onRetryTiles: () => void;
  unknownBeyondM: number;
  /** 다시 계산한 결과의 점선이 지도에 있다. */
  gridShown: boolean;
}

function Method({ value, label, checked, disabled, onChange, name }: {
  value: View;
  label: string;
  checked: boolean;
  disabled: boolean;
  onChange: (view: View) => void;
  name: string;
}) {
  return (
    <label className="flex min-h-8 flex-1 basis-40 cursor-pointer items-center gap-2 rounded-[3px] border border-line px-2 py-1 has-[:checked]:border-accent has-[:checked]:bg-accent-soft has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-70">
      <input
        type="radio"
        name={name}
        value={value}
        checked={checked}
        disabled={disabled}
        onChange={() => onChange(value)}
        className="size-4 shrink-0 accent-accent"
      />
      <span className="min-w-0 font-medium">{label}</span>
    </label>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="flex min-h-8 cursor-pointer items-center gap-2">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="size-4 shrink-0 accent-accent"
      />
      <span className="min-w-0">{label}</span>
    </label>
  );
}

/** 지금 방식 그림을 쓸 수 없거나 타일을 받지 못했을 때 */
function PictureNotes({ currentPicture, onRetryPicture, tileFailed, onRetryTiles }: Pick<
  ViewSectionProps,
  "currentPicture" | "onRetryPicture" | "tileFailed" | "onRetryTiles"
>) {
  return (
    <div role="status">
      {currentPicture.kind === "absent" ? <p className="m-0 mt-1 text-[13px] text-warn-ink">{text.view.noPicture}</p> : null}
      {currentPicture.kind === "failed" ? (
        <div className="mt-1 text-[13px] text-warn-ink">
          <p className="m-0">{text.view.pictureFailed}</p>
          <p className="m-0" lang={currentPicture.lang}>
            {currentPicture.message}
          </p>
          <Button className="mt-1" aria-label={text.view.pictureRetryName} onClick={onRetryPicture}>
            {text.view.retry}
          </Button>
        </div>
      ) : null}
      {tileFailed ? (
        <p className="m-0 mt-1 flex flex-wrap items-center gap-2 text-[13px] text-warn-ink">
          <span>{text.view.tileError}</span>
          <Button aria-label={text.view.tileRetryName} onClick={onRetryTiles}>
            {text.view.tileRetry}
          </Button>
        </p>
      ) : null}
    </div>
  );
}

export function ViewSection(props: ViewSectionProps) {
  const { view, onView, editing, toggles, onToggles, unknownBeyondM, gridShown } = props;
  const headingId = useId();
  const name = useId();
  const percent = Math.round(toggles.opacity * 100);
  const set = (change: Partial<Toggles>): void => onToggles({ ...toggles, ...change });
  const shown: View = editing ? "now" : view;

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.view.heading}
      </h2>
      <fieldset className="m-0 mt-2 flex min-w-0 flex-wrap gap-2 border-0 p-0">
        <legend className="sr-only">{text.view.method}</legend>
        <Method name={name} value="now" label={text.view.now} checked={shown === "now"} disabled={false} onChange={onView} />
        <Method name={name} value="trial" label={text.view.trial} checked={shown === "trial"} disabled={editing} onChange={onView} />
      </fieldset>
      {editing ? <p className="m-0 mt-1 text-[13px] text-ink-2">{text.view.editingNote}</p> : null}

      <fieldset className="m-0 mt-2 min-w-0 border-0 p-0">
        <legend className="p-0 text-[13px] text-ink-2">{text.view.show}</legend>
        <Check label={text.view.picture} checked={toggles.picture} onChange={(picture) => set({ picture })} />
        {toggles.picture ? (
          <label className="flex min-w-0 items-center gap-2 pl-6 text-[13px]">
            <span aria-hidden="true" className="shrink-0 text-ink-2">
              {text.view.opacity}
            </span>
            <input
              type="range"
              min={0}
              max={100}
              step={5}
              value={percent}
              aria-label={text.view.opacityName}
              aria-valuetext={text.view.opacityValue(percent)}
              onChange={(event) => set({ opacity: Number(event.target.value) / 100 })}
              className="h-8 min-w-0 flex-1 cursor-pointer accent-accent"
            />
            <span aria-hidden="true" className="w-9 shrink-0 text-right tabular-nums text-ink-2">
              {text.view.opacityValue(percent)}
            </span>
          </label>
        ) : null}
        <PictureNotes {...props} />
        <Check label={text.view.arrows} checked={toggles.arrows} onChange={(arrows) => set({ arrows })} />
        <Check label={text.view.errorMap} checked={toggles.errorMap} onChange={(errorMap) => set({ errorMap })} />
        <Check label={text.view.summits} checked={toggles.summits} onChange={(summits) => set({ summits })} />
      </fieldset>

      <Legend
        arrows={toggles.arrows}
        grid={gridShown}
        errorMap={toggles.errorMap}
        summits={toggles.summits}
        points={editing}
        unknownBeyondM={unknownBeyondM}
      />
    </section>
  );
}

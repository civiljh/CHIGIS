/** "보기": 보는 지도, 옛 지도 그림과 기호 점 켜고 끄기, 범례 */
import { useId } from "react";
import { Button } from "@/components/button";
import { PANEL } from "@/components/graph/panel";
import { foreignLang } from "@/components/zone/server-text";
import type { OldmapResult } from "@/lib/api/oldmap";
import { useLanguage } from "@/lib/i18n/language";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import { SYMBOL_MIN_ZOOM, type Mode, type TileKind } from "@/lib/oldmap/overlay";
import { Legend } from "./legend";

export interface Toggles {
  picture: boolean;
  /** 0–1 */
  opacity: number;
  symbols: boolean;
}

/** 옛 지도 그림의 상태. `current`는 시험판이 없어 지금 방식의 그림을 쓰는 것 */
export type PictureState =
  | { kind: "trial" | "current" | "loading" | "absent" }
  | { kind: "failed"; message: string };

interface ViewSectionProps {
  result: OldmapResult;
  mode: Mode;
  onMode: (mode: Mode) => void;
  toggles: Toggles;
  onToggles: (toggles: Toggles) => void;
  picture: PictureState;
  onRetryPicture: () => void;
  /** 받지 못한 지도 파일 */
  failed: Readonly<Record<TileKind | "picture", boolean>>;
  onRetryTiles: (kind: TileKind | "picture") => void;
  /** 지도의 줌. 아직 모르면 null */
  zoom: number | null;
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

function TileNotes({ failed, onRetryTiles }: Pick<ViewSectionProps, "failed" | "onRetryTiles">) {
  const notes = [
    ["land", text.tiles.land, text.tiles.landRetryName],
    ["symbols", text.tiles.symbols, text.tiles.symbolsRetryName],
    ["picture", text.tiles.picture, text.tiles.pictureRetryName],
  ] as const;
  return (
    <div role="status">
      {notes.map(([kind, message, name]) =>
        failed[kind] ? (
          <p key={kind} className="m-0 mt-1 flex flex-wrap items-center gap-2 text-[13px] text-warn-ink">
            <span>{message}</span>
            <Button aria-label={name} onClick={() => onRetryTiles(kind)}>
              {text.tiles.retry}
            </Button>
          </p>
        ) : null,
      )}
    </div>
  );
}

function PictureNotes({ picture, onRetryPicture }: Pick<ViewSectionProps, "picture" | "onRetryPicture">) {
  const language = useLanguage();
  return (
    <div role="status" className="text-[13px]">
      {picture.kind === "trial" || picture.kind === "current" ? (
        <p className="m-0 pl-6 text-ink-2">{text.view.pictureCovers}</p>
      ) : null}
      {picture.kind === "current" ? <p className="m-0 pl-6 text-warn-ink">{text.view.pictureApart}</p> : null}
      {picture.kind === "absent" ? <p className="m-0 pl-6 text-warn-ink">{text.view.noPicture}</p> : null}
      {picture.kind === "failed" ? (
        <div className="pl-6 text-warn-ink">
          <p className="m-0">{text.view.pictureFailed}</p>
          <p className="m-0" lang={foreignLang(picture.message, language)}>
            {picture.message}
          </p>
          <Button className="mt-1" aria-label={text.view.pictureRetryName} onClick={onRetryPicture}>
            {text.view.retry}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

export function ViewSection(props: ViewSectionProps) {
  const { result, mode, onMode, toggles, onToggles, zoom } = props;
  const headingId = useId();
  const name = useId();
  const percent = Math.round(toggles.opacity * 100);
  const set = (change: Partial<Toggles>): void => onToggles({ ...toggles, ...change });
  const modes = [
    ["old", text.view.old],
    ["now", text.view.now],
    ["change", text.view.change],
  ] as const;

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.view.heading}
      </h2>
      <fieldset className="m-0 mt-2 flex min-w-0 flex-wrap gap-2 border-0 p-0">
        <legend className="sr-only">{text.view.mode}</legend>
        {modes.map(([value, label]) => (
          <label
            key={value}
            className="flex min-h-8 flex-auto cursor-pointer whitespace-nowrap items-center gap-2 rounded-[3px] border border-line px-2 py-1 has-[:checked]:border-accent has-[:checked]:bg-accent-soft"
          >
            <input
              type="radio"
              name={name}
              value={value}
              checked={mode === value}
              onChange={() => onMode(value)}
              className="size-4 shrink-0 accent-accent"
            />
            <span className="font-medium">{label}</span>
          </label>
        ))}
      </fieldset>

      <fieldset className="m-0 mt-2 min-w-0 border-0 p-0">
        <legend className="p-0 text-[13px] text-ink-2">{text.view.show}</legend>
        <Check label={text.view.picture} checked={toggles.picture} onChange={(picture) => set({ picture })} />
        {toggles.picture ? (
          <>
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
            <PictureNotes {...props} />
          </>
        ) : null}
        <Check label={text.view.symbols} checked={toggles.symbols} onChange={(symbols) => set({ symbols })} />
        {toggles.symbols && zoom !== null && zoom < SYMBOL_MIN_ZOOM ? (
          <p className="m-0 pl-6 text-[13px] text-warn-ink">{text.view.symbolsTooFar}</p>
        ) : null}
      </fieldset>
      <TileNotes failed={props.failed} onRetryTiles={props.onRetryTiles} />

      <Legend result={result} mode={mode} symbols={toggles.symbols} />
    </section>
  );
}

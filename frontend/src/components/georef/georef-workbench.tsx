"use client";

/**
 * 결과가 있을 때의 화면: 지도와 왼쪽 패널(좁으면 지도 아래). 보기·고치기·누른 자리의 상태를 여기서 갖고
 * 지도에 그릴 것을 만든다. 저장하는 것은 없으며, 다시 계산은 서버에 보내기만 한다.
 */
import { useEffect, useMemo, useReducer, useRef, useState, type ReactNode } from "react";
import { foreignLang } from "@/components/zone/server-text";
import { getHistoryMap, type HistoryMapResponse } from "@/lib/api/history-map";
import type { GeorefResult, LonLatPair, TransformId } from "@/lib/api/georef";
import { addedKey, editReducer } from "@/lib/georef/edit";
import { keepEdits, keptEdits } from "@/lib/georef/kept-edits";
import { round7 } from "@/lib/georef/format";
import { boundsAround, boundsOf, isInside } from "@/lib/georef/geo";
import { mapData, type CurrentFit, type View } from "@/lib/georef/map-data";
import { georefMessages as text } from "@/lib/georef/messages";
import { isStale, planFit } from "@/lib/georef/plan";
import type { HistoryPicture } from "@/lib/histmap/layer";
import { useLanguage, type Language } from "@/lib/i18n/language";
import { qualityMessages } from "@/lib/quality/messages";
import { useRequest, type Loaded } from "@/lib/quality/use-request";
import { AboutSection } from "./about-section";
import { CompareSection } from "./compare-section";
import { EditSection, type Adding, type EditNotice } from "./edit-section";
import { GeorefMap, type GeorefMapHandle, type LoadedMapLibre, type MapProbe } from "./georef-map";
import { SpotSection, type Spot } from "./spot-section";
import { useFits } from "./use-fits";
import { VerdictSection } from "./verdict-section";
import { ViewSection, type PictureState, type Toggles } from "./view-section";

/** 처음: 옛 지도 그림(70%)과 화살표만 */
const INITIAL_TOGGLES: Toggles = { picture: true, opacity: 0.7, arrows: true, errorMap: false, summits: false };
/** "지도에서 보기"로 담는 둘레 */
const SHOW_RADIUS_M = 300;

/** 시험판의 옛 지도 타일. 지문을 주소에 붙여 다시 만든 파일을 바로 받게 한다. */
function trialPictureOf(result: GeorefResult): HistoryPicture {
  const { sha256, min_zoom, max_zoom, tile_size, bounds } = result.tiles;
  const url = `/tiles/georef.pmtiles?v=${sha256.slice(0, 12)}`;
  return { tiles: { url, min_zoom, max_zoom, tile_size, bounds }, attribution: result.attribution };
}

function pictureStateOf(history: Loaded<HistoryMapResponse>, language: Language): PictureState {
  if (history.status === "loading") return { kind: "loading" };
  if (history.status === "ready") return { kind: history.data.map ? "ready" : "absent" };
  const message = history.error?.message ?? qualityMessages.unexpected;
  return { kind: "failed", message, lang: foreignLang(message, language) };
}

interface GeorefWorkbenchProps {
  result: GeorefResult;
  /** 뒤로 가기, 언어 스위치, 제목 */
  header: ReactNode;
  loadMaplibre?: (() => Promise<LoadedMapLibre>) | undefined;
}

export function GeorefWorkbench({ result, header, loadMaplibre }: GeorefWorkbenchProps) {
  const language = useLanguage();
  const history = useRequest(getHistoryMap);
  const mapRef = useRef<GeorefMapHandle>(null);
  const [view, setView] = useState<View>("now");
  const [toggles, setToggles] = useState<Toggles>(INITIAL_TOGGLES);
  const [edits, dispatch] = useReducer(editReducer, result.points, keptEdits);
  useEffect(() => keepEdits(result.points, edits), [result.points, edits]);
  const [editOpen, setEditOpen] = useState(false);
  const [sheetChoice, setSheetChoice] = useState(() => result.sheets[0]?.id ?? "");
  const [editing, setEditing] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [adding, setAdding] = useState<Adding | null>(null);
  const [notice, setNotice] = useState<EditNotice | null>(null);
  const [transform, setTransform] = useState<TransformId>(result.trial.transform);
  const [spot, setSpot] = useState<Spot | null>(null);
  const [tileFailed, setTileFailed] = useState(false);
  const [tileRetry, setTileRetry] = useState(0);

  const sheetEdit = editing === null ? null : (edits[editing] ?? null);
  const outlineOf = (sheet: string): readonly LonLatPair[] =>
    result.sheets.find((item) => item.id === sheet)?.outline ?? [];

  const select = (key: string): void => {
    setSelected(key);
    const point = sheetEdit?.points.find((item) => item.key === key);
    if (point) setNotice({ kind: "selected", number: point.number });
  };
  const fits = useFits((sheet, key) => {
    if (sheet === editing) select(key);
  });

  const entry = editing === null ? undefined : fits.entries[editing];
  const done = entry?.done ?? null;
  const stale = Boolean(sheetEdit && done && isStale(done.plan, sheetEdit, transform));
  const currentFit = useMemo<CurrentFit | null>(
    () => (done && !stale ? { keys: done.plan.keys, result: done.result } : null),
    [done, stale],
  );
  const planned = sheetEdit ? planFit(sheetEdit, transform) : null;

  // 고치는 동안에는 지금 방식의 그림만 본다. 고른 값은 바꾸지 않아 끝내면 되돌아간다.
  const shownView: View = sheetEdit ? "now" : view;
  const { arrows, errorMap, summits } = toggles;
  // 고치지 않을 때 누른 점과 확인 지점에는 고리를 그린다(그 층이 보일 때).
  const hit = spot?.hit;
  const picked =
    (hit?.kind === "point" && arrows) || (hit?.kind === "summit" && summits) ? hit.position : null;
  const data = useMemo(
    () =>
      mapData({
        result,
        view: shownView,
        show: { arrows, errorMap, summits },
        edit: sheetEdit ? { sheet: sheetEdit, selected, fit: currentFit, adding } : null,
        picked,
      }),
    [result, shownView, arrows, errorMap, summits, sheetEdit, selected, currentFit, adding, picked],
  );

  const trialPicture = useMemo(() => trialPictureOf(result), [result]);
  const currentPicture = history.state.status === "ready" ? history.state.data.map : null;
  const picture = !toggles.picture ? null : shownView === "trial" ? trialPicture : currentPicture;

  const stopEditing = (): void => {
    setEditing(null);
    setSelected(null);
    setAdding(null);
    setNotice(null);
  };

  const startEditing = (sheet: string): void => {
    dispatch({ type: "open", sheet, points: result.points });
    stopEditing();
    setEditing(sheet);
    setSpot(null);
    const bounds = boundsOf(outlineOf(sheet));
    if (bounds) mapRef.current?.fitTo(bounds);
    mapRef.current?.reveal();
  };

  const cancelAdding = (): void => {
    setAdding(null);
    setNotice(null);
  };

  /** 두 단계 더하기의 한 걸음: 먼저 옛 지도의 자리, 다음에 지금 지도의 자리 */
  const place = (position: LonLatPair): void => {
    if (!sheetEdit || !adding) return;
    const at = round7(position);
    if (adding.old === null) {
      if (!isInside(at, outlineOf(sheetEdit.sheet))) return setNotice({ kind: "outside" });
      setAdding({ old: at });
      return setNotice(null);
    }
    dispatch({ type: "add", sheet: sheetEdit.sheet, old: adding.old, target: at });
    setSelected(addedKey(sheetEdit.sheet, sheetEdit.nextNumber));
    setNotice({ kind: "added", number: sheetEdit.nextNumber });
    setAdding(null);
  };

  const probe = ({ position, hit: found, pointKey }: MapProbe): void => {
    if (!sheetEdit) return setSpot({ hit: found });
    if (adding) return place(position);
    if (pointKey !== null) select(pointKey);
  };

  const move = (key: string, target: LonLatPair): void => {
    if (!sheetEdit) return;
    dispatch({ type: "move", sheet: sheetEdit.sheet, key, target: round7(target) });
    select(key);
  };

  useEffect(() => {
    if (!adding) return;
    const cancel = (event: KeyboardEvent): void => {
      if (event.key !== "Escape") return;
      setAdding(null);
      setNotice(null);
    };
    window.addEventListener("keydown", cancel);
    return () => window.removeEventListener("keydown", cancel);
  }, [adding]);

  return (
    <main className="flex min-h-dvh flex-col lg:grid lg:h-dvh lg:grid-cols-[26rem_minmax(0,1fr)] lg:grid-rows-[auto_minmax(0,1fr)]">
      <div className="px-3 pt-3 lg:col-start-1 lg:row-start-1 lg:border-r lg:border-line">{header}</div>
      <div className="mt-2 h-[55dvh] min-h-72 shrink-0 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:mt-0 lg:h-full lg:min-h-0">
        <GeorefMap
          ref={mapRef}
          data={data}
          picture={picture}
          opacity={toggles.opacity}
          canDrag={sheetEdit !== null && adding === null}
          marked={adding !== null}
          tileRetry={tileRetry}
          onProbe={probe}
          onMoved={move}
          onTileFailed={setTileFailed}
          loadMaplibre={loadMaplibre}
        >
          {adding ? (
            <p aria-hidden="true" className="m-0 self-center rounded-[3px] border border-accent bg-surface px-3 py-1.5 text-[14px] font-medium shadow-md">
              {notice?.kind === "outside" ? text.edit.add.outsideSheet : adding.old === null ? text.edit.add.stepOne : text.edit.add.stepTwo}
            </p>
          ) : null}
        </GeorefMap>
      </div>
      <div data-georef-panel="" className="min-w-0 px-3 pb-4 lg:col-start-1 lg:row-start-2 lg:min-h-0 lg:overflow-y-auto lg:border-r lg:border-line">
        <p className="m-0 mt-1">{text.guide}</p>
        <ViewSection
          view={view}
          onView={setView}
          editing={sheetEdit !== null}
          toggles={toggles}
          onToggles={setToggles}
          currentPicture={pictureStateOf(history.state, language)}
          onRetryPicture={history.retry}
          tileFailed={tileFailed}
          onRetryTiles={() => {
            setTileFailed(false);
            setTileRetry((count) => count + 1);
          }}
          unknownBeyondM={result.error_map.unknown_beyond_m}
          gridShown={data.grid.features.length > 0}
        />
        <VerdictSection verification={result.verification} language={language} />
        <CompareSection result={result} language={language} />
        <EditSection
          result={result}
          language={language}
          open={editOpen}
          onOpen={(open) => {
            setEditOpen(open);
            if (!open) stopEditing();
          }}
          sheetChoice={sheetChoice}
          onSheet={(sheet) => {
            setSheetChoice(sheet);
            if (sheetEdit) startEditing(sheet);
          }}
          edit={sheetEdit}
          onStart={() => startEditing(sheetChoice)}
          onStop={stopEditing}
          selected={selected}
          onShow={(key) => {
            const point = sheetEdit?.points.find((item) => item.key === key);
            if (!point) return;
            select(key);
            mapRef.current?.fitTo(boundsAround(point.target, SHOW_RADIUS_M));
            mapRef.current?.reveal();
          }}
          onToggle={(key) => sheetEdit && dispatch({ type: "toggle", sheet: sheetEdit.sheet, key })}
          onMove={move}
          onRemove={(key) => {
            if (!sheetEdit) return;
            dispatch({ type: "remove", sheet: sheetEdit.sheet, key });
            if (selected === key) setSelected(null);
            setNotice(null);
          }}
          adding={adding}
          onAddStart={() => {
            setAdding({ old: null });
            setNotice(null);
            mapRef.current?.reveal();
          }}
          onAddCenter={() => {
            const center = mapRef.current?.center();
            if (center) place(center);
          }}
          onAddCancel={cancelAdding}
          notice={notice}
          onUndo={() => sheetEdit && dispatch({ type: "undo", sheet: sheetEdit.sheet })}
          onReset={() => sheetEdit && dispatch({ type: "reset", sheet: sheetEdit.sheet })}
          transform={transform}
          onTransform={setTransform}
          planned={planned}
          onRun={() => planned?.ok && fits.run(planned.plan)}
          entry={entry}
          stale={stale}
          currentFit={currentFit}
          pixels={fits.pixels}
        />
        {sheetEdit ? null : <SpotSection result={result} spot={spot} view={shownView} />}
        <AboutSection result={result} language={language} />
      </div>
    </main>
  );
}

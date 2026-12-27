"use client";

/**
 * 결과가 있을 때의 화면: 지도와 왼쪽 패널(좁으면 지도 아래). 보는 지도, 켠 것, 누른 칸의 상태를 여기서 갖는다.
 */
import { useMemo, useRef, useState, type ReactNode } from "react";
import type { LonLatPair } from "@/lib/api/georef";
import type { OldmapResult } from "@/lib/api/oldmap";
import { useLanguage } from "@/lib/i18n/language";
import { cellAt, type Cell } from "@/lib/oldmap/grid";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import type { Lookup, Mode, OldmapView, TileKind } from "@/lib/oldmap/overlay";
import { AboutSection } from "./about-section";
import { CitySection } from "./city-section";
import { OldmapMap, type LoadedMapLibre, type OldmapMapHandle } from "./oldmap-map";
import { namesOf, SpotSection } from "./spot-section";
import { TestSection } from "./test-section";
import { usePicture } from "./use-picture";
import { ViewSection, type Toggles } from "./view-section";

/** 처음: 칸만 */
const INITIAL_TOGGLES: Toggles = { picture: false, opacity: 0.6, symbols: false };
type Failures = Readonly<Record<TileKind | "picture", boolean>>;

interface Spot {
  cell: Cell;
  found: Lookup;
}

interface OldmapWorkbenchProps {
  result: OldmapResult;
  /** 뒤로 가기, 언어 스위치, 제목 */
  header: ReactNode;
  loadMaplibre?: (() => Promise<LoadedMapLibre>) | undefined;
}

export function OldmapWorkbench({ result, header, loadMaplibre }: OldmapWorkbenchProps) {
  const language = useLanguage();
  const picture = usePicture();
  const mapRef = useRef<OldmapMapHandle>(null);
  const [mode, setMode] = useState<Mode>("old");
  const [toggles, setToggles] = useState<Toggles>(INITIAL_TOGGLES);
  const [spot, setSpot] = useState<Spot | null>(null);
  const [zoom, setZoom] = useState<number | null>(null);
  const [failed, setFailed] = useState<Failures>({ land: false, symbols: false, picture: false });
  const [retries, setRetries] = useState({ land: 0, symbols: 0, picture: 0 });

  const found = spot?.found ?? null;
  const values = typeof found === "object" && found !== null && !failed.land ? found : null;
  const picked = values && spot ? spot.cell : null;
  const view = useMemo<OldmapView>(
    () => ({ result, mode, symbols: toggles.symbols, picked }),
    [result, mode, toggles.symbols, picked],
  );
  const names = values ? namesOf(result, values) : null;

  const probe = (position: LonLatPair): void => {
    const map = mapRef.current;
    if (!map) return;
    const cell = cellAt(position, result.cell_m);
    // 타일의 칸은 가운데를 덮는 것이 확인돼 있다. 가운데가 화면 밖이면 누른 자리에서 찾는다.
    let looked = map.lookup(cell.center);
    if (typeof looked !== "object") {
      const atPointer = map.lookup(position);
      if (typeof atPointer === "object") looked = atPointer;
    }
    setSpot({ cell, found: looked });
  };

  return (
    <main className="flex min-h-dvh flex-col lg:grid lg:h-dvh lg:grid-cols-[26rem_minmax(0,1fr)] lg:grid-rows-[auto_minmax(0,1fr)]">
      <div className="px-3 pt-3 lg:col-start-1 lg:row-start-1 lg:border-r lg:border-line">{header}</div>
      <div className="mt-2 h-[55dvh] min-h-72 shrink-0 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:mt-0 lg:h-full lg:min-h-0">
        <OldmapMap
          ref={mapRef}
          view={view}
          picture={toggles.picture ? picture.picture : null}
          opacity={toggles.opacity}
          retries={retries}
          onProbe={probe}
          onZoom={setZoom}
          onTileFailed={(kind, value) =>
            setFailed((current) => (current[kind] === value ? current : { ...current, [kind]: value }))
          }
          loadMaplibre={loadMaplibre}
        >
          {/* 좁은 화면에서는 "누른 자리"가 지도 아래 멀리 있어 값을 지도 위에도 적는다. 읽어 주는 것은 패널이다. */}
          {names ? (
            <p aria-hidden="true" data-spot-chip="" className="m-0 rounded-[3px] border border-line bg-surface px-2 py-1 text-[13px] shadow-md lg:hidden">
              {names.old} · {text.spot.level} {names.level} · {text.spot.now} {names.now}
            </p>
          ) : null}
        </OldmapMap>
      </div>
      <div data-oldmap-panel="" className="relative min-w-0 px-3 pb-4 lg:col-start-1 lg:row-start-2 lg:min-h-0 lg:overflow-y-auto lg:border-r lg:border-line">
        <p className="m-0 mt-1">{text.guide}</p>
        <ViewSection
          result={result}
          mode={mode}
          onMode={setMode}
          toggles={toggles}
          onToggles={setToggles}
          picture={picture.state}
          onRetryPicture={picture.retry}
          failed={failed}
          onRetryTiles={(kind) => {
            setFailed((current) => ({ ...current, [kind]: false }));
            setRetries((current) => ({ ...current, [kind]: current[kind] + 1 }));
          }}
          zoom={zoom}
        />
        <CitySection result={result} />
        <TestSection result={result} />
        <SpotSection
          result={result}
          found={found}
          unavailable={failed.land}
          onCenter={() => {
            const center = mapRef.current?.center();
            if (center) probe(center);
            mapRef.current?.reveal();
          }}
        />
        <AboutSection result={result} language={language} />
      </div>
    </main>
  );
}

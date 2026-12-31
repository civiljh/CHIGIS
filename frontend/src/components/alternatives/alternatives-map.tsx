"use client";

/**
 * 대안의 지도: 위험도(지도 화면과 같은 색과 불투명도), 지정구역, 시 경계 위에 고른 대안의 구역은 진한 선,
 * 다른 대안의 구역은 가는 회색 선. 처음과 보는 대안을 바꿀 때 그 대안이 다 보이게 맞춘다.
 */
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { Button } from "@/components/button";
import { ScreenMap, type LoadedMapLibre } from "@/components/screen-map/screen-map";
import { LevelSwatch } from "@/components/ui";
import { SelectField } from "@/components/zone/field";
import {
  AlternativeLayers,
  OTHER_LINE,
  SELECTED_LINE,
  type AlternativeLayerState,
} from "@/lib/alternatives/map-layers";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import type { PlanZone } from "@/lib/alternatives/model";
import type { Bounds, Level, Meta } from "@/lib/api";
import { useLanguage } from "@/lib/i18n/language";
import { AnalysisLayers } from "@/lib/map/analysis-layers";
import { DEFAULT_OPACITY, type LayerState } from "@/lib/map/layer-specs";
import { OverlayRegistry } from "@/lib/map/overlays";
import { messages } from "@/lib/messages";
import { boundsOf } from "@/lib/zone/geometry";
import { DATA_STATUS_LABELS } from "@/lib/zone/messages";

export interface MapAlternative {
  id: string;
  name: string;
  zones: readonly PlanZone[];
}

interface AlternativesMapProps {
  alternatives: readonly MapAlternative[];
  chosenId: string;
  /** 지도를 다시 맞출 때를 가리는 열쇠(보는 버전과 대안) */
  focusKey: string;
  /** 받기 전이면 null: 배경지도와 구역만 그린다. */
  meta: Meta | null;
  onChoose: (id: string) => void;
  loadMaplibre?: (() => Promise<LoadedMapLibre>) | undefined;
}

const analysisState = (meta: Meta | null): LayerState => ({
  meta,
  view: { kind: "risk", heritageType: "tomb" },
  scale: "classes",
  opacity: DEFAULT_OPACITY,
  references: { designated: true, protection: false, waterways: false, boundary: true },
  selection: null,
});

function zoneState(alternatives: readonly MapAlternative[], chosenId: string): AlternativeLayerState {
  const geometries = (chosen: boolean) =>
    alternatives
      .filter((item) => (item.id === chosenId) === chosen)
      .flatMap((item) => item.zones.map((zone) => zone.geometry));
  return { selected: geometries(true), others: geometries(false) };
}

/** 이 너비(px)보다 좁은 지도는 아래의 출처 표시(두 줄)와 축척이 구역의 아랫변을 가린다. */
const NARROW_MAP_PX = 480;
/** 좁은 지도에서는 맞출 범위를 구역 높이의 이만큼 남쪽으로 넓혀, 구역 아래에 그 자리를 남긴다. */
const SOUTH_ROOM = 0.25;

/** 구역을 모두 담는 범위. `southRoom`만큼(높이에 견준 값) 남쪽을 넓힌다. */
function unionBounds(zones: readonly PlanZone[], southRoom: number): Bounds | null {
  const all = zones.map((zone) => boundsOf(zone.geometry));
  if (all.length === 0) return null;
  const south = Math.min(...all.map((bounds) => bounds[1]));
  const north = Math.max(...all.map((bounds) => bounds[3]));
  return [
    Math.min(...all.map((bounds) => bounds[0])),
    south - (north - south) * southRoom,
    Math.max(...all.map((bounds) => bounds[2])),
    north,
  ];
}

/** 범례의 선 기호. 지도의 선과 같은 색과 굵기다. */
function LineSymbol({ line }: { line: typeof SELECTED_LINE | typeof OTHER_LINE }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 12" className="h-3 w-5 shrink-0">
      <path d="M1 6h18" stroke="#ffffff" strokeWidth={line.casing} />
      <path d="M1 6h18" stroke={line.color} strokeWidth={line.width} />
    </svg>
  );
}

export function AlternativesMap(props: AlternativesMapProps) {
  const { alternatives, chosenId, focusKey, meta, onChoose, loadMaplibre } = props;
  useLanguage();
  const pickerId = useId();
  const [registry] = useState(() => new OverlayRegistry());
  const mapBox = useRef<HTMLDivElement>(null);
  const zonesRef = useRef<AlternativeLayers | null>(null);
  const analysisRef = useRef<AnalysisLayers | null>(null);
  const [tileError, setTileError] = useState(false);
  /** 늘리면 분석 결과의 레이어를 다시 넣어 지도 파일을 다시 받는다. */
  const [attempt, setAttempt] = useState(0);
  const [zoom, setZoom] = useState<number | null>(null);

  const [narrow, setNarrow] = useState(false);
  useLayoutEffect(() => {
    const box = mapBox.current;
    if (!box) return;
    const measure = () => setNarrow(box.clientWidth > 0 && box.clientWidth < NARROW_MAP_PX);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    return () => observer.disconnect();
  }, []);

  const chosen = alternatives.find((item) => item.id === chosenId);
  const [focused, setFocused] = useState<{ key: string | null; bounds: Bounds | null }>({ key: null, bounds: null });
  const fitKey = `${narrow ? "narrow" : "wide"}:${focusKey}`;
  if (chosen && focused.key !== fitKey) {
    setFocused({ key: fitKey, bounds: unionBounds(chosen.zones, narrow ? SOUTH_ROOM : 0) });
  }

  const latest = useRef(props);
  useEffect(() => {
    latest.current = props;
  });

  useEffect(() => {
    const analysis = new AnalysisLayers(analysisState(latest.current.meta), {
      onHover: () => undefined,
      onTileError: setTileError,
      // 위험도는 색으로만 그리므로, 무늬를 못 넣어도 읽는 데 문제가 없다(오류는 레이어가 콘솔에 남긴다).
      onPatternError: () => undefined,
    });
    analysisRef.current = analysis;
    const unregister = registry.register(analysis, "base");
    return () => {
      unregister();
      analysisRef.current = null;
    };
  }, [registry, attempt]);

  useEffect(() => {
    const layers = new AlternativeLayers(zoneState(latest.current.alternatives, latest.current.chosenId));
    zonesRef.current = layers;
    const unregister = registry.register(layers, "top");
    return () => {
      unregister();
      zonesRef.current = null;
    };
  }, [registry]);

  useEffect(() => {
    analysisRef.current?.setState(analysisState(meta));
  }, [meta]);

  useEffect(() => {
    zonesRef.current?.setState(zoneState(alternatives, chosenId));
  }, [alternatives, chosenId]);

  const tooFar = meta !== null && zoom !== null && zoom < meta.layers.grid.min_zoom;
  const notReal = meta !== null && meta.analysis.data_status !== "real" ? meta.analysis.data_status : null;

  return (
    <div className="min-w-0 print:hidden">
      <SelectField id={pickerId} label={text.map.picker} value={chosenId} onChange={onChoose}>
        {alternatives.map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
      </SelectField>
      <div ref={mapBox} className="mt-1 h-[280px] overflow-hidden rounded-[3px] border border-line">
        <ScreenMap
          registry={registry}
          text={text.map}
          focus={focused.bounds}
          onZoom={setZoom}
          loadMaplibre={loadMaplibre}
        >
          <div role="status" className="flex flex-col items-start gap-1">
            {tooFar ? (
              <p className="pointer-events-auto m-0 rounded-[3px] border border-line bg-surface px-2 py-1 text-[13px] shadow-md">
                {messages.analysis.zoomHint}
              </p>
            ) : null}
            {tileError ? (
              <div className="pointer-events-auto flex flex-wrap items-center gap-2 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-2 py-1 text-[13px] text-warn-ink shadow-md">
                <p className="m-0">{messages.analysis.tileError}</p>
                <Button
                  onClick={() => {
                    // 누른 단추가 사라지므로 지도로 초점을 옮긴다.
                    mapBox.current?.querySelector("canvas")?.focus({ preventScroll: true });
                    setTileError(false);
                    setAttempt((count) => count + 1);
                  }}
                >
                  {messages.analysis.tileRetry}
                </Button>
              </div>
            ) : null}
          </div>
        </ScreenMap>
      </div>
      <ul className="m-0 mt-1 flex list-none flex-wrap items-center gap-x-3 gap-y-1 p-0 text-[13px]">
        <li className="font-medium">{text.map.legendRisk}</li>
        {text.levels.map((label, index) => (
          <li key={label} className="flex items-center gap-1">
            <LevelSwatch metric="risk" level={(index + 1) as Level} />
            {label}
          </li>
        ))}
        <li className="flex items-center gap-1">
          <LineSymbol line={SELECTED_LINE} />
          {text.map.selected}
        </li>
        <li className="flex items-center gap-1">
          <LineSymbol line={OTHER_LINE} />
          {text.map.others}
        </li>
      </ul>
      {notReal ? (
        <p className="m-0 mt-1 inline-block rounded-[3px] border border-warn-ink/40 bg-warn-soft px-1.5 text-[13px] text-warn-ink">
          {DATA_STATUS_LABELS[notReal]}
        </p>
      ) : null}
    </div>
  );
}

"use client";

import type * as MapLibre from "maplibre-gl";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
} from "react";
import { MapAddressSearch } from "@/components/address/map-address-search";
import { PatternNotice, TileNotice, ZoomNotice } from "@/components/analysis-notices";
import { BasemapNotice } from "@/components/basemap-notice";
import { DataStatusBadge } from "@/components/data-status";
import { useAnalysisLayers } from "@/hooks/use-analysis-layers";
import { useAddressMark } from "@/lib/address/use-address-mark";
import type { LngLat } from "@/lib/coords";
import { useHistoryLayer } from "@/lib/histmap/use-history-layer";
import { useLanguage } from "@/lib/i18n/language";
import { BASEMAP_STYLE_URL } from "@/lib/map/config";
import { MapController, type MapLibreModule } from "@/lib/map/controller";
import { registerPmtiles } from "@/lib/map/pmtiles";
import { messages } from "@/lib/messages";
import { clearSelection, selectCell } from "@/lib/selection";
import { useMapStore } from "@/lib/store";

type LoadedMapLibre = MapLibreModule & Pick<typeof MapLibre, "setWorkerUrl" | "addProtocol">;

/** 지도는 브라우저에서만 만든다. maplibre-gl을 나중에 불러오면 서버에서 화면을 미리 만들 때 영향이 없다. */
const importMapLibre = (): Promise<LoadedMapLibre> => import("maplibre-gl");

function selectAt(point: LngLat): void {
  if (useMapStore.getState().cellSelectionEnabled) void selectCell({ lon: point.lng, lat: point.lat });
}

/** 지도를 아예 보이지 못한 까닭. 문장은 그릴 때 지금 언어로 만든다(모르는 값은 그대로 보인다). */
type FatalKey = "fatal" | "loadFailed";
const isFatalKey = (value: string): value is FatalKey => value === "fatal" || value === "loadFailed";
const fatalSentence = (value: string): string => (isFatalKey(value) ? messages.map[value] : value);

/** 지도의 그림판(캔버스). 지도 버튼이나 출처 표기는 해당하지 않는다. */
const isCanvas = (target: EventTarget): boolean => target instanceof HTMLCanvasElement;

/** 키보드로 고를 화면 가운데 표시 */
function Crosshair() {
  const lines = "M16 3v10M16 19v10M3 16h10M19 16h10";
  return (
    <svg
      aria-hidden="true"
      data-crosshair=""
      viewBox="0 0 32 32"
      className="pointer-events-none absolute left-1/2 top-1/2 z-10 size-8 -translate-x-1/2 -translate-y-1/2"
      fill="none"
      strokeLinecap="round"
    >
      <path d={lines} stroke="var(--color-surface)" strokeWidth="4" />
      <path d={lines} stroke="var(--color-ink)" strokeWidth="1.5" />
    </svg>
  );
}

interface MapViewProps {
  /** 시험에서 불러오기 실패를 흉내 내려고 바꿀 수 있다. */
  loadMaplibre?: () => Promise<LoadedMapLibre>;
}

export function MapView({ loadMaplibre = importMapLibre }: MapViewProps = {}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const controllerRef = useRef<MapController | null>(null);
  const descriptionId = useId();
  const phase = useMapStore((state) => state.phase);
  const basemap = useMapStore((state) => state.basemap);
  const fitRequest = useMapStore((state) => state.fitRequest);
  const fatalError = useMapStore((state) => state.fatalError);
  const boundsRequest = useMapStore((state) => state.boundsRequest);
  const selectionEnabled = useMapStore((state) => state.cellSelectionEnabled);
  const [crosshair, setCrosshair] = useState(false);
  /** 마우스나 손가락으로 눌러 초점이 온 것인지. 그때는 십자를 보이지 않는다. */
  const pointerPressed = useRef(false);

  useAnalysisLayers();
  useHistoryLayer();
  useAddressMark();
  const language = useLanguage();

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    let cancelled = false;
    let controller: MapController | null = null;
    const seenBounds = useMapStore.getState().boundsRequest?.id ?? 0;

    loadMaplibre()
      .then((maplibre) => {
        if (cancelled) return;
        // 번들 안에서는 워커 주소를 스스로 찾지 못한다. 지도를 만들기 전에 반드시 알려 줘야 한다.
        maplibre.setWorkerUrl(
          new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString(),
        );
        registerPmtiles(maplibre);
        const store = useMapStore.getState();
        controller = new MapController({
          container,
          maplibre,
          styleUrl: BASEMAP_STYLE_URL,
          initialBasemap: store.basemap,
          // 다른 화면에 다녀온 지도는 보던 자리에서 연다.
          initialView: store.viewport,
          describedBy: descriptionId,
          callbacks: {
            onPhase: store.setPhase,
            onRetrying: store.setRetrying,
            onRetryResult: (connected) => store.setRetryFailed(!connected),
            onPointer: store.setPointer,
            onViewport: store.setViewport,
            onClick: selectAt,
            onFatal: () => store.setFatalError("fatal"),
          },
        });
        controllerRef.current = controller;
        // 앞의 지도가 이미 따른 부탁을 다시 따르면 보던 자리를 잃는다.
        const request = store.boundsRequest;
        if (request && (store.viewport === null || request.id > seenBounds)) controller.fitTo(request.bounds);
        void controller.start();
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        console.error("지도 구성요소를 불러오지 못했습니다.", error);
        useMapStore.getState().setFatalError("loadFailed");
      });

    return () => {
      cancelled = true;
      controller?.dispose();
      controllerRef.current = null;
      // 지도와 함께 사라진 상태. 보던 자리(viewport)는 남겨 다음 지도가 이어 쓴다.
      useMapStore.setState({ phase: "loading", fatalError: null, retrying: false, retryFailed: false, pointer: null });
    };
  }, [descriptionId, loadMaplibre]);

  // 패널을 여닫아 지도 칸의 크기가 바뀌면 지도를 다시 맞춘다.
  useEffect(() => {
    const container = containerRef.current;
    if (!container || typeof ResizeObserver === "undefined") return;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => controllerRef.current?.resize());
    });
    observer.observe(container);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, []);

  useEffect(() => {
    controllerRef.current?.setBasemap(basemap);
  }, [basemap]);

  // 지명, 지도 버튼, 지도의 이름을 새 언어로. 지도는 그대로 둔다.
  useEffect(() => {
    controllerRef.current?.updateLanguage();
  }, [language]);

  useEffect(() => {
    if (fitRequest > 0) controllerRef.current?.fit();
  }, [fitRequest]);

  useEffect(() => {
    if (boundsRequest) controllerRef.current?.fitTo(boundsRequest.bounds);
  }, [boundsRequest]);

  const handleFocus = (event: FocusEvent): void => {
    if (isCanvas(event.target)) setCrosshair(!pointerPressed.current);
  };

  const handleBlur = (): void => {
    pointerPressed.current = false;
    setCrosshair(false);
  };

  const handlePointerDown = (): void => {
    pointerPressed.current = true;
    setCrosshair(false);
  };

  // 지도의 Enter와 Esc. 방향키와 확대·축소는 지도가 처리한다.
  const handleKeyDown = (event: KeyboardEvent): void => {
    if (!isCanvas(event.target)) return;
    pointerPressed.current = false;
    setCrosshair(true);
    const { cellSelectionEnabled, selection } = useMapStore.getState();
    if (!cellSelectionEnabled) return;
    if (event.key === "Enter") {
      const center = controllerRef.current?.center();
      if (!center) return;
      event.preventDefault();
      selectAt(center);
    } else if (event.key === "Escape" && selection.status !== "none") {
      event.preventDefault();
      clearSelection();
    }
  };

  return (
    <>
      <div
        className="absolute inset-0"
        onFocus={handleFocus}
        onBlur={handleBlur}
        onPointerDown={handlePointerDown}
        onPointerUp={() => (pointerPressed.current = false)}
        onKeyDown={handleKeyDown}
      >
        <div ref={containerRef} data-map-state={phase} className="h-full w-full bg-map-blank" />
      </div>
      {crosshair && selectionEnabled ? <Crosshair /> : null}
      <p id={descriptionId} className="sr-only">
        {messages.map.description}
      </p>
      {phase === "loading" && !fatalError ? (
        <p
          aria-hidden="true"
          className="chigis-delayed pointer-events-none absolute left-1/2 top-32 z-10 -translate-x-1/2 whitespace-nowrap rounded-[3px] border border-line bg-surface px-3 py-1.5 text-[14px] text-ink-2 shadow-md"
        >
          {messages.map.loading}
        </p>
      ) : null}
      <div className="pointer-events-none absolute inset-x-3 right-14 top-3 z-10 flex flex-col gap-2">
        <MapAddressSearch />
        <DataStatusBadge />
        <BasemapNotice onRetry={() => void controllerRef.current?.retry()} />
        <TileNotice />
        <PatternNotice />
        <ZoomNotice />
      </div>
      {fatalError ? (
        <div className="absolute inset-0 z-10 grid place-items-center bg-surface-2 p-4">
          <p role="alert" className="m-0 max-w-md rounded-[3px] border border-warn-ink/40 bg-warn-soft p-3 text-[14px] text-warn-ink">
            {fatalSentence(fatalError)}
          </p>
        </div>
      ) : null}
    </>
  );
}

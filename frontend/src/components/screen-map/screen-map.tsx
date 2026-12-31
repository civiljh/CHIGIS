"use client";

/**
 * 화면마다 따로 두는 지도의 공통 틀. 지도 화면과 같은 `MapController`를 쓰되 부르는 화면의 `OverlayRegistry`를
 * 넣어 지도 화면의 저장소와 섞이지 않게 한다. 지도를 만들고 없애기, 불러오기 실패, 배경지도 실패와 다시 시도,
 * 크기와 언어, 키보드(그림판에 초점을 주면 가운데 십자, Enter로 그 자리)를 맡는다. 그림의 등록, 누름의 처리,
 * 문구는 부르는 화면이 넣는다.
 */
import type * as MapLibre from "maplibre-gl";
import {
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
} from "react";
import { Button } from "@/components/button";
import type { Bounds } from "@/lib/api";
import type { LonLatPair } from "@/lib/api/georef";
import { useLanguage } from "@/lib/i18n/language";
import { BASEMAP_STYLE_URL } from "@/lib/map/config";
import { MapController, type MapLibreModule } from "@/lib/map/controller";
import type { OverlayRegistry } from "@/lib/map/overlays";
import { registerPmtiles } from "@/lib/map/pmtiles";
import { messages } from "@/lib/messages";
import type { MapPhase } from "@/lib/store";

export type LoadedMapLibre = MapLibreModule & Pick<typeof MapLibre, "setWorkerUrl" | "addProtocol">;

/** 지도는 브라우저에서만 만든다. maplibre-gl을 나중에 불러오면 화면을 미리 만들 때 영향이 없다. */
const importMapLibre = (): Promise<LoadedMapLibre> => import("maplibre-gl");

export interface ScreenMapHandle {
  /** 지도 가운데. 지도가 없으면 null */
  center(): LonLatPair | null;
  fitTo(bounds: Bounds): void;
  /** 지도가 화면에 보이게 옮긴다(좁은 화면에서 패널 아래를 보고 있을 때) */
  reveal(): void;
}

/** 지도에 쓰는 문구. 화면의 사전에서 지금 언어의 것을 그대로 넘긴다. */
export interface ScreenMapText {
  description: string;
  loading: string;
  basemap: { text: string; retry: string; retrying: string; retryFailed: string };
  keptReadable: string;
}

interface ScreenMapProps {
  ref?: Ref<ScreenMapHandle> | undefined;
  /** 이 화면의 그림 목록. 화면이 사는 동안 같은 것을 넘긴다. */
  registry: OverlayRegistry;
  text: ScreenMapText;
  /** 지도를 누른 자리. 그림판에서 Enter를 누르면 지도 가운데. 없으면 누름과 가운데 십자가 없다. */
  onProbe?: ((position: LonLatPair) => void) | undefined;
  onZoom?: ((zoom: number) => void) | undefined;
  /** 지도 가운데 십자를 늘 보인다. */
  marked?: boolean | undefined;
  /** 지도를 만들 때와 이 값(객체)이 바뀔 때 이 범위를 보인다. */
  focus?: Bounds | null | undefined;
  /** 지도 위 안내를 왼쪽에 붙일지(`start`), 너비를 채울지(`stretch`) */
  overlayAlign?: "stretch" | "start" | undefined;
  /** 지도 위에 겹치는 안내 */
  children?: ReactNode;
  loadMaplibre?: (() => Promise<LoadedMapLibre>) | undefined;
}

/** 지도의 그림판(캔버스). 지도 버튼이나 출처 표기는 해당하지 않는다. */
const isCanvas = (target: EventTarget): boolean => target instanceof HTMLCanvasElement;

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

type Fatal = "fatal" | "loadFailed";

function centerOf(controller: MapController | null): LonLatPair | null {
  const center = controller?.center();
  return center ? [center.lng, center.lat] : null;
}

export function ScreenMap({ ref, loadMaplibre = importMapLibre, ...props }: ScreenMapProps) {
  const { registry, text, onProbe, marked = false, focus = null, overlayAlign = "stretch", children } = props;
  const language = useLanguage();
  const containerRef = useRef<HTMLDivElement>(null);
  const controllerRef = useRef<MapController | null>(null);
  const descriptionId = useId();
  const [phase, setPhase] = useState<MapPhase>("loading");
  const [fatal, setFatal] = useState<Fatal | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [retryFailed, setRetryFailed] = useState(false);
  const [crosshair, setCrosshair] = useState(false);
  /** 마우스나 손가락으로 눌러 초점이 온 것인지. 그때는 십자를 보이지 않는다. */
  const pointerPressed = useRef(false);

  /** 지도 안의 처리기와 효과가 언제나 지금의 값을 읽게 한다. */
  const latest = useRef(props);
  useEffect(() => {
    latest.current = props;
  });

  useImperativeHandle(ref, () => ({
    center: () => centerOf(controllerRef.current),
    fitTo: (bounds) => controllerRef.current?.fitTo(bounds),
    reveal: () => containerRef.current?.scrollIntoView?.({ block: "nearest" }),
  }));

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    let cancelled = false;
    let controller: MapController | null = null;

    loadMaplibre()
      .then((maplibre) => {
        if (cancelled) return;
        // 번들 안에서는 워커 주소를 스스로 찾지 못한다. 지도를 만들기 전에 반드시 알려 줘야 한다.
        maplibre.setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString());
        registerPmtiles(maplibre);
        controller = new MapController({
          container,
          maplibre,
          styleUrl: BASEMAP_STYLE_URL,
          initialBasemap: "standard",
          describedBy: descriptionId,
          overlays: registry,
          callbacks: {
            onPhase: setPhase,
            onRetrying: setRetrying,
            onRetryResult: (connected) => setRetryFailed(!connected),
            onPointer: () => undefined,
            onViewport: (viewport) => latest.current.onZoom?.(viewport.zoom),
            onClick: (point) => latest.current.onProbe?.([point.lng, point.lat]),
            onFatal: () => setFatal("fatal"),
          },
        });
        controllerRef.current = controller;
        // 지도를 만들기 전이면 `MapController`가 담아 두었다가 만든 뒤에 옮긴다.
        if (latest.current.focus) controller.fitTo(latest.current.focus);
        void controller.start();
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        console.error("지도 구성요소를 불러오지 못했습니다.", error);
        setFatal("loadFailed");
      });

    return () => {
      cancelled = true;
      controller?.dispose();
      controllerRef.current = null;
    };
  }, [descriptionId, loadMaplibre, registry]);

  useEffect(() => {
    if (focus) controllerRef.current?.fitTo(focus);
  }, [focus]);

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

  // 지명, 지도 버튼, 지도의 이름을 새 언어로. 지도는 그대로 둔다.
  useEffect(() => {
    controllerRef.current?.updateLanguage();
  }, [language]);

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
  const handleKeyDown = (event: KeyboardEvent): void => {
    if (!isCanvas(event.target)) return;
    pointerPressed.current = false;
    setCrosshair(true);
    const probe = latest.current.onProbe;
    if (event.key !== "Enter" || !probe) return;
    const center = centerOf(controllerRef.current);
    if (!center) return;
    event.preventDefault();
    probe(center);
  };

  return (
    <div className="relative h-full w-full">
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
      {((crosshair && onProbe) || marked) && !fatal ? <Crosshair /> : null}
      <p id={descriptionId} className="sr-only">
        {text.description}
      </p>
      {phase === "loading" && !fatal ? (
        <p
          aria-hidden="true"
          className="chigis-delayed pointer-events-none absolute left-1/2 top-32 z-10 -translate-x-1/2 whitespace-nowrap rounded-[3px] border border-line bg-surface px-3 py-1.5 text-[14px] text-ink-2 shadow-md"
        >
          {text.loading}
        </p>
      ) : null}
      <div
        className={`pointer-events-none absolute inset-x-3 right-14 top-3 z-10 flex flex-col gap-2 ${overlayAlign === "start" ? "items-start" : ""}`}
      >
        {children}
        <div role="status" className={`flex justify-center ${overlayAlign === "start" ? "self-stretch" : ""}`}>
          {phase === "fallback" ? (
            <div className="pointer-events-auto flex max-w-[640px] flex-wrap items-center gap-x-3 gap-y-2 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-3 py-2 text-[13px] text-warn-ink shadow-md">
              <div className="min-w-0 flex-1 basis-52">
                <p className="m-0">{text.basemap.text}</p>
                {retryFailed && !retrying ? <p className="m-0 mt-1 font-medium">{text.basemap.retryFailed}</p> : null}
              </div>
              <Button variant="primary" onClick={() => void controllerRef.current?.retry()} disabled={retrying}>
                {retrying ? text.basemap.retrying : text.basemap.retry}
              </Button>
            </div>
          ) : null}
        </div>
      </div>
      {fatal ? (
        <div className="absolute inset-0 z-10 grid place-items-center bg-surface-2 p-4">
          <p role="alert" className="m-0 max-w-md rounded-[3px] border border-warn-ink/40 bg-warn-soft p-3 text-[14px] text-warn-ink">
            {messages.map[fatal]} {text.keptReadable}
          </p>
        </div>
      ) : null}
    </div>
  );
}

"use client";

/**
 * 위치 맞춤 화면의 지도. 지도 화면과 같은 `MapController`를 쓰되 이 페이지만의 `OverlayRegistry`를 넣어
 * 지도 화면의 저장소와 섞이지 않게 한다. 옛 지도 그림은 `HistoryLayer`(아래 층), 벡터 그림은 `GeorefOverlay`다.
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
import { georefMessages as text } from "@/lib/georef/messages";
import type { MapData } from "@/lib/georef/map-data";
import { GeorefOverlay, type Hit } from "@/lib/georef/overlay";
import { HistoryLayer, type HistoryPicture } from "@/lib/histmap/layer";
import { useLanguage } from "@/lib/i18n/language";
import { BASEMAP_STYLE_URL } from "@/lib/map/config";
import { MapController, type MapLibreModule } from "@/lib/map/controller";
import { OverlayRegistry } from "@/lib/map/overlays";
import { registerPmtiles } from "@/lib/map/pmtiles";
import { messages } from "@/lib/messages";
import type { MapPhase } from "@/lib/store";

export type LoadedMapLibre = MapLibreModule & Pick<typeof MapLibre, "setWorkerUrl" | "addProtocol">;

/** 지도는 브라우저에서만 만든다. maplibre-gl을 나중에 불러오면 화면을 미리 만들 때 영향이 없다. */
const importMapLibre = (): Promise<LoadedMapLibre> => import("maplibre-gl");

/** 누른 자리에서 가장 가까운 것을 찾는 거리(화소). 손가락도 있으므로 지도 화면의 마우스보다 넉넉히 둔다. */
const CLICK_REACH_PX = 10;

/** 지도를 누른 자리. `hit`은 가장 위의 것, `pointKey`는 점만 찾은 것 */
export interface MapProbe {
  position: LonLatPair;
  hit: Hit | null;
  pointKey: string | null;
}

export interface GeorefMapHandle {
  /** 지도 가운데. 지도가 없으면 null */
  center(): LonLatPair | null;
  fitTo(bounds: Bounds): void;
  /** 지도가 화면에 보이게 옮긴다(좁은 화면에서 패널 아래를 보고 있을 때) */
  reveal(): void;
}

interface GeorefMapProps {
  ref: Ref<GeorefMapHandle>;
  data: MapData;
  /** null이면 옛 지도 그림을 그리지 않는다. */
  picture: HistoryPicture | null;
  opacity: number;
  canDrag: boolean;
  /** 지도 가운데 십자를 늘 보인다(점을 더하는 중) */
  marked: boolean;
  tileRetry: number;
  onProbe: (probe: MapProbe) => void;
  onMoved: (key: string, position: LonLatPair) => void;
  onTileFailed: (failed: boolean) => void;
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

function probeAt(overlay: GeorefOverlay | null, onProbe: (probe: MapProbe) => void, position: LonLatPair): void {
  if (!overlay) return;
  onProbe({
    position,
    hit: overlay.hitAt(position, CLICK_REACH_PX),
    pointKey: overlay.pointAt(position, CLICK_REACH_PX),
  });
}

export function GeorefMap({ ref, loadMaplibre = importMapLibre, ...props }: GeorefMapProps) {
  const { data, picture, opacity, marked, tileRetry, children } = props;
  const language = useLanguage();
  const containerRef = useRef<HTMLDivElement>(null);
  const controllerRef = useRef<MapController | null>(null);
  const registryRef = useRef<OverlayRegistry | null>(null);
  const overlayRef = useRef<GeorefOverlay | null>(null);
  const historyRef = useRef<HistoryLayer | null>(null);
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
    const registry = new OverlayRegistry();
    registryRef.current = registry;
    const overlay = new GeorefOverlay(latest.current.data, {
      canDrag: () => latest.current.canDrag,
      onMoved: (key, position) => latest.current.onMoved(key, position),
    });
    overlayRef.current = overlay;
    const unregister = registry.register(overlay, "top");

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
            onViewport: () => undefined,
            onClick: (point) => probeAt(overlayRef.current, latest.current.onProbe, [point.lng, point.lat]),
            onFatal: () => setFatal("fatal"),
          },
        });
        controllerRef.current = controller;
        void controller.start();
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        console.error("지도 구성요소를 불러오지 못했습니다.", error);
        setFatal("loadFailed");
      });

    return () => {
      cancelled = true;
      unregister();
      controller?.dispose();
      controllerRef.current = null;
      registryRef.current = null;
      overlayRef.current = null;
    };
  }, [descriptionId, loadMaplibre]);

  useEffect(() => {
    overlayRef.current?.setData(data);
  }, [data]);

  const pictureUrl = picture?.tiles.url ?? null;
  // 그림을 바꾸면(지금 방식 ↔ 시험판) 소스를 새로 넣고, 다시 받기를 눌러도 그렇게 한다.
  useEffect(() => {
    const registry = registryRef.current;
    const info = latest.current.picture;
    if (!registry || !info || info.tiles.url !== pictureUrl) return;
    const layer = new HistoryLayer(info, latest.current.opacity, (failed) => latest.current.onTileFailed(failed));
    historyRef.current = layer;
    const unregister = registry.register(layer, "backdrop");
    return () => {
      unregister();
      historyRef.current = null;
      // 그림을 끄거나 바꾸면 앞의 실패는 지난 일이다.
      latest.current.onTileFailed(false);
    };
  }, [pictureUrl, tileRetry]);

  // 타일 주소가 같은 새 정보(언어를 바꿔 다시 받은 것)는 출처 표기만 고친다.
  useEffect(() => {
    if (picture) historyRef.current?.update(picture);
  }, [picture]);

  useEffect(() => {
    historyRef.current?.setOpacity(opacity);
  }, [opacity]);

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
    if (event.key !== "Enter") return;
    const center = centerOf(controllerRef.current);
    if (!center) return;
    event.preventDefault();
    probeAt(overlayRef.current, latest.current.onProbe, center);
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
      {(crosshair || marked) && !fatal ? <Crosshair /> : null}
      <p id={descriptionId} className="sr-only">
        {text.map.description}
      </p>
      {phase === "loading" && !fatal ? (
        <p
          aria-hidden="true"
          className="chigis-delayed pointer-events-none absolute left-1/2 top-32 z-10 -translate-x-1/2 whitespace-nowrap rounded-[3px] border border-line bg-surface px-3 py-1.5 text-[14px] text-ink-2 shadow-md"
        >
          {text.map.loading}
        </p>
      ) : null}
      <div className="pointer-events-none absolute inset-x-3 right-14 top-3 z-10 flex flex-col gap-2">
        {children}
        <div role="status" className="flex justify-center">
          {phase === "fallback" ? (
            <div className="pointer-events-auto flex max-w-[640px] flex-wrap items-center gap-x-3 gap-y-2 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-3 py-2 text-[13px] text-warn-ink shadow-md">
              <div className="min-w-0 flex-1 basis-52">
                <p className="m-0">{text.map.basemap.text}</p>
                {retryFailed && !retrying ? <p className="m-0 mt-1 font-medium">{text.map.basemap.retryFailed}</p> : null}
              </div>
              <Button variant="primary" onClick={() => void controllerRef.current?.retry()} disabled={retrying}>
                {retrying ? text.map.basemap.retrying : text.map.basemap.retry}
              </Button>
            </div>
          ) : null}
        </div>
      </div>
      {fatal ? (
        <div className="absolute inset-0 z-10 grid place-items-center bg-surface-2 p-4">
          <p role="alert" className="m-0 max-w-md rounded-[3px] border border-warn-ink/40 bg-warn-soft p-3 text-[14px] text-warn-ink">
            {messages.map[fatal]} {text.map.keptReadable}
          </p>
        </div>
      ) : null}
    </div>
  );
}

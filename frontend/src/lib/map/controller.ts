import type * as MapLibre from "maplibre-gl";
import type { MapMouseEvent, MapOptions, StyleSpecification } from "maplibre-gl";
import type { Bounds } from "@/lib/api";
import type { LngLat } from "@/lib/coords";
import { currentLanguage } from "@/lib/i18n/language";
import { messages } from "@/lib/messages";
import {
  createBlankStyle,
  loadBasemapStyle,
  localizeLabels,
  placeNameExpression,
  referencesPlaceName,
  type StyleJson,
} from "@/lib/map/basemap-style";
import {
  MAP_FONT_FAMILY,
  MAX_BOUNDS,
  MAX_ZOOM,
  MIN_ZOOM,
  STUDY_AREA_BOUNDS,
} from "@/lib/map/config";
import { canvasPoint, screenSpot, type ScreenSpot } from "@/lib/map/cursor";
import { warmUpMapFont } from "@/lib/map/font";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import { MAP_LOCALE } from "@/lib/map/locale";
import { mapOverlays, type OverlayRegistry } from "@/lib/map/overlays";
import { StudyAreaControl } from "@/lib/map/study-area-control";
import { TileFailureTracker } from "@/lib/map/tile-failures";
import type { BasemapChoice, MapPhase, MapViewport } from "@/lib/store";

/** MapController가 쓰는 maplibre-gl의 부분. 시험에서는 가짜 모듈을 넣는다. */
export type MapLibreModule = Pick<typeof MapLibre, "Map" | "NavigationControl" | "ScaleControl">;

export interface MapControllerCallbacks {
  onPhase: (phase: MapPhase) => void;
  onRetrying: (retrying: boolean) => void;
  /** 다시 시도가 끝났을 때. 실패하면 false */
  onRetryResult: (connected: boolean) => void;
  onPointer: (point: LngLat | null) => void;
  onViewport: (viewport: MapViewport) => void;
  /** 지도를 누르거나 두드린 위치 */
  onClick: (point: LngLat) => void;
  /** 지도를 아예 만들지 못했을 때(WebGL 미지원 등) */
  onFatal: (message: string) => void;
}

export interface MapControllerOptions {
  container: HTMLElement;
  maplibre: MapLibreModule;
  styleUrl: string;
  initialBasemap: BasemapChoice;
  /** 앞서 보던 위치와 확대. 없으면 경주시 전체로 연다. */
  initialView?: MapViewport | null;
  callbacks: MapControllerCallbacks;
  /** 지도 캔버스의 aria-describedby로 연결할 설명 요소의 id */
  describedBy?: string;
  loadStyle?: (url: string, options: { signal: AbortSignal }) => Promise<StyleJson>;
  warmUpFont?: () => Promise<unknown>;
  prefersReducedMotion?: () => boolean;
  createTracker?: () => TileFailureTracker;
  /** 스타일을 적용한 뒤 이 시간 안에 배경지도 데이터가 하나도 도착하지 않으면 쓸 수 없다고 본다. */
  watchdogMs?: number;
  /** 지도에 끼워 넣는 그림의 목록. 기본은 화면 전체가 함께 쓰는 목록 */
  overlays?: OverlayRegistry;
}

/** blank: 사용자가 "배경 없음"을 고름, fallback: 배경지도를 쓸 수 없어 대신 표시 */
type StyleMode = "standard" | "blank" | "fallback";

type StyleResult = { kind: "style"; style: StyleJson } | { kind: "failed" } | { kind: "stale" };

export const WATCHDOG_MS = 20_000;
const FIT_DURATION_MS = 600;
/** 범위를 부탁받아 옮길 때 가장 크게 확대하는 줌과 둘레 여백 */
const REQUEST_MAX_ZOOM = 16;
const REQUEST_PADDING = 32;
/** 보이지 않는 자리 표시 레이어. 이 화면의 레이어는 언제나 이 바로 아래에 둔다. */
export const ANCHOR_LAYER_ID = `${LAYER_ID_PREFIX}anchor`;
/** `ANCHOR_LAYER_ID` 바로 아래의 자리. 과거 지도처럼 분석 결과 아래에 깔 그림이 여기에 들어간다. */
export const BACKDROP_ANCHOR_LAYER_ID = `${LAYER_ID_PREFIX}backdrop-anchor`;
/** MapLibre는 CJK 글자를 이 글꼴 목록으로 직접 그린다. 앞의 글꼴이 없으면 뒤의 시스템 글꼴을 쓴다. */
const LOCAL_IDEOGRAPH_FONT_FAMILY = `${MAP_FONT_FAMILY}, "Malgun Gothic", "Apple SD Gothic Neo", sans-serif`;

function readsReducedMotion(): boolean {
  return typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;
}

function sourceIdOf(event: object): string | undefined {
  const value = (event as { sourceId?: unknown }).sourceId;
  return typeof value === "string" ? value : undefined;
}

function hasTile(event: object): boolean {
  return Boolean((event as { tile?: unknown }).tile);
}

function errorMessageOf(event: object): string {
  const { error } = event as { error?: unknown };
  return error instanceof Error ? error.message : String(error);
}

/** 지명을 담은 첫 레이어: 마지막 면·선 레이어 뒤의 첫 symbol. 없으면 첫 symbol, 그것도 없으면 undefined */
export function findLabelLayerId(layers: readonly { id: string; type: string }[]): string | undefined {
  const lastShape = layers.reduce((last, layer, index) => (layer.type === "symbol" ? last : index), -1);
  const isSymbol = (layer: { type: string }): boolean => layer.type === "symbol";
  return (layers.slice(lastShape + 1).find(isSymbol) ?? layers.find(isSymbol))?.id;
}

/** 배경지도의 지명을 지금 언어로 고친다. 이 화면이 넣은 레이어는 각자 고친다. */
function relabelPlaceNames(map: MapLibre.Map): void {
  const next = placeNameExpression(currentLanguage());
  for (const layer of map.getStyle().layers) {
    if (layer.type !== "symbol" || layer.id.startsWith(LAYER_ID_PREFIX)) continue;
    const field: unknown = layer.layout?.["text-field"];
    if (!referencesPlaceName(field) || JSON.stringify(field) === JSON.stringify(next)) continue;
    map.setLayoutProperty(layer.id, "text-field", next as never);
  }
}

/** 지도에 붙은 버튼의 이름. MapLibre는 만들 때의 문구를 두므로 직접 고친다. */
function renameControl(container: HTMLElement, selector: string, name: string): void {
  const button = container.querySelector(selector);
  if (!button) return;
  button.setAttribute("aria-label", name);
  button.setAttribute("title", name);
}

/**
 * MapLibre 지도 하나의 생명주기를 맡는다. 배경지도 스타일을 받아 지도를 만들고, 실패하면 단색 배경으로 바꾸며,
 * 화면에는 store 콜백으로만 알린다. React와 무관하므로 StrictMode의 이중 실행에서도 dispose()만 부르면 정리된다.
 */
export class MapController {
  private readonly container: HTMLElement;
  private readonly maplibre: MapLibreModule;
  private readonly styleUrl: string;
  private readonly initialView: MapViewport | null;
  private readonly callbacks: MapControllerCallbacks;
  private readonly describedBy: string | undefined;
  private readonly loadStyle: NonNullable<MapControllerOptions["loadStyle"]>;
  private readonly warmUpFont: () => Promise<unknown>;
  private readonly prefersReducedMotion: () => boolean;
  private readonly tracker: TileFailureTracker;
  private readonly watchdogMs: number;
  private readonly overlays: OverlayRegistry;

  private map: MapLibre.Map | null = null;
  private studyArea: StudyAreaControl | null = null;
  private basemap: BasemapChoice;
  private mode: StyleMode = "standard";
  private cachedStyle: StyleJson | null = null;
  private started = false;
  private disposed = false;
  private inFlight: AbortController | null = null;
  private requestSeq = 0;
  private styleGeneration = 0;
  private styleReady = false;
  private awaitingIdle = false;
  private successesSinceStyle = 0;
  private watchdog: ReturnType<typeof setTimeout> | null = null;
  private retryInFlight = false;
  /** 지금 스타일의 배경지도 소스 */
  private basemapSources = new Set<string>();
  private pendingBounds: Bounds | null = null;
  /** 마지막 마우스 위치. 마우스가 그대로인 채 지도가 바뀌면 이 자리의 좌표를 다시 구한다. */
  private cursor: ScreenSpot | null = null;

  constructor(options: MapControllerOptions) {
    this.container = options.container;
    this.maplibre = options.maplibre;
    this.styleUrl = options.styleUrl;
    this.basemap = options.initialBasemap;
    this.initialView = options.initialView ?? null;
    this.callbacks = options.callbacks;
    this.describedBy = options.describedBy;
    this.loadStyle = options.loadStyle ?? loadBasemapStyle;
    this.warmUpFont = options.warmUpFont ?? warmUpMapFont;
    this.prefersReducedMotion = options.prefersReducedMotion ?? readsReducedMotion;
    this.tracker = (options.createTracker ?? (() => new TileFailureTracker()))();
    this.watchdogMs = options.watchdogMs ?? WATCHDOG_MS;
    this.overlays = options.overlays ?? mapOverlays;
  }

  /** 스타일을 받아 지도를 만든다. 한 번만 실행된다. */
  async start(): Promise<void> {
    if (this.disposed || this.started) return;
    this.started = true;
    this.callbacks.onPhase("loading");
    this.callbacks.onPointer(null);

    if (this.basemap === "none") {
      this.createMap(createBlankStyle(), "blank");
      return;
    }

    const fontReady = this.warmUpFont().catch(() => undefined);
    const result = await this.resolveStandardStyle({ fresh: false });
    if (this.disposed) return;

    // 받는 동안 사용자가 "배경 없음"을 골랐을 수 있다. 그 선택을 따른다.
    if (this.selectedBasemap === "none") {
      this.createMap(createBlankStyle(), "blank");
      return;
    }
    if (result.kind !== "style") {
      // 스타일을 받지 못했다. 글꼴은 지명 글자에만 필요하므로 기다리지 않는다.
      this.callbacks.onPhase("fallback");
      this.createMap(createBlankStyle(), "fallback");
      return;
    }

    await fontReady;
    if (this.disposed) return;
    this.createMap(result.style, "standard");
  }

  /** 배경지도를 다시 받아 본다. 안내의 "다시 시도" 단추가 부른다. */
  async retry(): Promise<void> {
    if (this.disposed || !this.map || this.mode !== "fallback" || this.retryInFlight) return;
    this.retryInFlight = true;
    this.callbacks.onRetrying(true);
    let connected = false;
    try {
      const result = await this.resolveStandardStyle({ fresh: true });
      if (this.disposed || this.mode !== "fallback" || this.basemap !== "standard") return;
      if (result.kind !== "style") return;
      connected = true;
      this.callbacks.onPhase("loading");
      this.applyStyle(result.style, "standard");
    } finally {
      this.retryInFlight = false;
      if (!this.disposed) {
        this.callbacks.onRetrying(false);
        this.callbacks.onRetryResult(connected);
      }
    }
  }

  /** await 뒤에도 최신 선택을 읽도록 getter로 감싼다(TypeScript가 앞선 비교로 좁힌 타입을 유지하지 않게 한다). */
  private get selectedBasemap(): BasemapChoice {
    return this.basemap;
  }

  setBasemap(choice: BasemapChoice): void {
    if (this.disposed || choice === this.basemap) return;
    this.basemap = choice;
    // 지도를 만들기 전이면 start()가 이 값을 읽어 처리한다.
    if (!this.map) return;

    this.abortInFlight();
    if (choice === "none") {
      this.callbacks.onPhase("loading");
      this.applyStyle(createBlankStyle(), "blank");
      return;
    }
    void this.showStandard();
  }

  /** 언어가 바뀐 뒤 지명, 지도 버튼과 지도의 이름을 지금 언어로 고친다. 지도를 다시 만들지 않는다. */
  updateLanguage(): void {
    const map = this.map;
    if (!map) return;
    if (this.styleReady) relabelPlaceNames(map);
    map.getCanvas().setAttribute("aria-label", messages.map.label);
    this.studyArea?.setLabel(messages.map.fitStudyArea);
    renameControl(this.container, ".maplibregl-ctrl-zoom-in", messages.map.zoomIn);
    renameControl(this.container, ".maplibregl-ctrl-zoom-out", messages.map.zoomOut);
    renameControl(this.container, ".maplibregl-ctrl-attrib-button", messages.map.attributionToggle);
  }

  /** 경주시 전체가 보이도록 이동한다. */
  fit(): void {
    this.map?.fitBounds(STUDY_AREA_BOUNDS, {
      padding: 0,
      duration: this.prefersReducedMotion() ? 0 : FIT_DURATION_MS,
    });
  }

  /** 부탁받은 범위로 옮긴다. 지도를 만들기 전이면 만든 뒤에 옮긴다. */
  fitTo(bounds: Bounds): void {
    if (this.disposed) return;
    if (!this.map) {
      this.pendingBounds = bounds;
      return;
    }
    const [west, south, east, north] = bounds;
    this.map.fitBounds(
      [
        [west, south],
        [east, north],
      ],
      { padding: REQUEST_PADDING, maxZoom: REQUEST_MAX_ZOOM, duration: this.prefersReducedMotion() ? 0 : FIT_DURATION_MS },
    );
  }

  /** 지도 가운데 좌표. 지도가 없으면 null */
  center(): LngLat | null {
    if (!this.map) return null;
    const { lng, lat } = this.map.getCenter();
    return { lng, lat };
  }

  /** 컨테이너 크기가 바뀐 뒤 지도를 맞춘다. */
  resize(): void {
    this.map?.resize();
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.cursor = null;
    this.abortInFlight();
    this.clearWatchdog();
    const map = this.map;
    this.map = null;
    if (!map) return;
    this.overlays.mapRemoved(map);
    map.remove();
  }

  // ---- 지도 만들기 ------------------------------------------------------------

  private createMap(style: StyleJson, mode: StyleMode): void {
    const options: MapOptions = {
      container: this.container,
      style: style as unknown as StyleSpecification,
      // `bounds`는 `center`, `zoom`보다 앞서므로 둘 가운데 하나만 준다.
      ...(this.initialView
        ? { center: [this.initialView.lng, this.initialView.lat], zoom: this.initialView.zoom }
        : { bounds: STUDY_AREA_BOUNDS, fitBoundsOptions: { padding: 0 } }),
      maxBounds: MAX_BOUNDS,
      minZoom: MIN_ZOOM,
      maxZoom: MAX_ZOOM,
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      maxPitch: 0,
      attributionControl: { compact: false },
      locale: MAP_LOCALE,
      localIdeographFontFamily: LOCAL_IDEOGRAPH_FONT_FAMILY,
    };

    let map: MapLibre.Map;
    try {
      map = new this.maplibre.Map(options);
    } catch (error) {
      console.error("지도를 만들지 못했습니다.", error);
      this.callbacks.onFatal(messages.map.fatal);
      return;
    }
    this.map = map;
    this.overlays.mapCreated(map);

    map.keyboard.disableRotation();
    map.touchZoomRotate.disableRotation();
    map.addControl(new this.maplibre.NavigationControl({ showCompass: false }), "top-right");
    this.studyArea = new StudyAreaControl({ label: messages.map.fitStudyArea, onActivate: () => this.fit() });
    map.addControl(this.studyArea, "top-right");
    // 아래쪽 모서리에 나중에 단 것은 위에 쌓인다. 출처 표기가 여러 줄이어도 축척 막대가 겹치지 않는다.
    map.addControl(new this.maplibre.ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-right");
    if (this.describedBy) map.getCanvas().setAttribute("aria-describedby", this.describedBy);

    map.on("click", this.handleClick);
    map.on("mousemove", this.handleMouseMove);
    map.on("mouseout", this.handleMouseOut);
    map.on("move", this.handleMove);
    map.on("error", this.handleError);
    map.on("sourcedata", this.handleSourceData);
    map.on("idle", this.handleIdle);

    this.beginStyle(style, mode);
    this.reportViewport();
    if (this.pendingBounds) this.fitTo(this.pendingBounds);
    this.pendingBounds = null;
  }

  // ---- 스타일 -----------------------------------------------------------------

  /** 스타일을 받는다. 같은 스타일을 이미 받아 두었으면 fresh가 아닌 한 그것을 쓴다. */
  private async resolveStandardStyle(options: { fresh: boolean }): Promise<StyleResult> {
    if (!options.fresh && this.cachedStyle) {
      // 받아 둔 뒤에 언어를 바꿨을 수 있다.
      return { kind: "style", style: localizeLabels(this.cachedStyle, currentLanguage()) };
    }
    this.abortInFlight();
    const controller = new AbortController();
    this.inFlight = controller;
    const requestId = ++this.requestSeq;
    try {
      const style = await this.loadStyle(this.styleUrl, { signal: controller.signal });
      if (this.disposed || controller.signal.aborted || requestId !== this.requestSeq) {
        return { kind: "stale" };
      }
      this.cachedStyle = style;
      return { kind: "style", style: structuredClone(style) };
    } catch {
      if (this.disposed || controller.signal.aborted || requestId !== this.requestSeq) {
        return { kind: "stale" };
      }
      return { kind: "failed" };
    } finally {
      if (this.inFlight === controller) this.inFlight = null;
    }
  }

  /** 지도가 있는 상태에서 일반 지도를 보인다. 받지 못하면 대체 배경으로 바꾼다. */
  private async showStandard(): Promise<void> {
    this.callbacks.onPhase("loading");
    const result = await this.resolveStandardStyle({ fresh: false });
    if (this.disposed || result.kind === "stale" || this.basemap !== "standard") return;
    if (result.kind === "failed") {
      this.enterFallback();
      return;
    }
    this.applyStyle(result.style, "standard");
  }

  private applyStyle(style: StyleJson, mode: StyleMode): void {
    if (!this.map) return;
    this.beginStyle(style, mode);
    // diff를 끄면 스타일을 통째로 바꾸고 style.load가 항상 발생한다.
    this.map.setStyle(style as unknown as StyleSpecification, { diff: false });
  }

  /** 새 스타일을 적용하기 직전·생성 직후에 상태를 되돌린다. */
  private beginStyle(style: StyleJson, mode: StyleMode): void {
    const map = this.map;
    if (!map) return;
    this.mode = mode;
    this.awaitingIdle = true;
    this.styleReady = false;
    this.successesSinceStyle = 0;
    this.tracker.reset();
    this.basemapSources = new Set(Object.keys(style.sources));
    this.overlays.styleCleared();
    const generation = ++this.styleGeneration;
    map.once("style.load", () => {
      if (this.disposed || generation !== this.styleGeneration) return;
      this.styleReady = true;
      // 스타일을 올리는 사이에 언어를 바꿨을 수 있다.
      relabelPlaceNames(map);
      this.attachOverlays(map);
      // 배경지도 소스가 없으면 기다릴 것이 없다. 이 화면의 지도 파일은 기다리지 않는다.
      if (this.basemapSources.size === 0) this.settle();
    });
    this.armWatchdog(mode);
  }

  private attachOverlays(map: MapLibre.Map): void {
    const labelId = findLabelLayerId(map.getStyle().layers);
    map.addLayer({ id: ANCHOR_LAYER_ID, type: "background", layout: { visibility: "none" } }, labelId);
    map.addLayer({ id: BACKDROP_ANCHOR_LAYER_ID, type: "background", layout: { visibility: "none" } }, ANCHOR_LAYER_ID);
    this.overlays.styleReady(map, { backdrop: BACKDROP_ANCHOR_LAYER_ID, base: ANCHOR_LAYER_ID, top: labelId });
  }

  /** 배경지도를 쓸 수 없다고 판단해 단색 배경으로 바꾸고 안내를 띄운다. 이미 그 상태면 아무것도 하지 않는다. */
  private enterFallback(): void {
    if (this.disposed || !this.map || this.mode === "fallback") return;
    this.abortInFlight();
    this.callbacks.onPhase("fallback");
    this.applyStyle(createBlankStyle(), "fallback");
  }

  private abortInFlight(): void {
    this.inFlight?.abort();
    this.inFlight = null;
  }

  // ---- 실패 감시 ---------------------------------------------------------------

  private armWatchdog(mode: StyleMode): void {
    this.clearWatchdog();
    if (mode !== "standard") return;
    this.watchdog = setTimeout(() => {
      this.watchdog = null;
      if (this.disposed || this.mode !== "standard" || !this.awaitingIdle) return;
      if (this.successesSinceStyle === 0) this.enterFallback();
    }, this.watchdogMs);
  }

  private clearWatchdog(): void {
    if (this.watchdog !== null) clearTimeout(this.watchdog);
    this.watchdog = null;
  }

  // ---- 지도 이벤트 --------------------------------------------------------------

  private readonly handleClick = (event: MapMouseEvent): void => {
    if (this.disposed) return;
    this.callbacks.onClick({ lng: event.lngLat.lng, lat: event.lngLat.lat });
  };

  private readonly handleMouseMove = (event: MapMouseEvent): void => {
    if (this.disposed || !this.map) return;
    this.cursor = screenSpot(this.map, event.point);
    this.callbacks.onPointer({ lng: event.lngLat.lng, lat: event.lngLat.lat });
  };

  private readonly handleMouseOut = (): void => {
    if (this.disposed) return;
    this.cursor = null;
    this.callbacks.onPointer(null);
  };

  private readonly handleMove = (): void => {
    if (this.disposed) return;
    this.reportViewport();
    this.reportCursor();
  };

  /** 마우스는 그대로인데 지도가 움직였거나 크기가 바뀌었다. 지도 칸 밖이 되었으면 마우스가 나간 것으로 본다. */
  private reportCursor(): void {
    const map = this.map;
    if (!map || !this.cursor) return;
    const point = canvasPoint(map, this.cursor);
    if (!point) {
      this.cursor = null;
      this.callbacks.onPointer(null);
      return;
    }
    const { lng, lat } = map.unproject(point);
    this.callbacks.onPointer({ lng, lat });
  }

  private reportViewport(): void {
    const map = this.map;
    if (!map) return;
    const center = map.getCenter();
    this.callbacks.onViewport({ lng: center.lng, lat: center.lat, zoom: map.getZoom() });
  }

  /**
   * 앱이 더한 소스(격자·유산 등)는 배경지도가 아니다. 지도에 없는 소스 ID는 스타일과 함께 온 것으로 본다.
   */
  private isBasemapSource(sourceId: string): boolean {
    if (this.basemapSources.has(sourceId)) return true;
    return !sourceId.startsWith(LAYER_ID_PREFIX) && !this.map?.getSource(sourceId);
  }

  /** 배경지도 소스(타일·메타데이터)의 오류만 센다. 글꼴·아이콘 오류는 서버가 끊겼다는 증거가 아니다. */
  private readonly handleError = (event: object): void => {
    if (this.disposed) return;
    const sourceId = sourceIdOf(event);
    if (sourceId === undefined) {
      // 듣는 곳이 있으면 MapLibre가 스스로 남기지 않는다. 소스의 오류는 각자 처리하고, 그 밖은 콘솔에 남긴다.
      console.warn("지도에서 오류가 났습니다.", errorMessageOf(event));
      return;
    }
    if (this.mode !== "standard" || !this.isBasemapSource(sourceId)) return;
    const tripped = hasTile(event) ? this.tracker.recordFailure() : this.tracker.trip();
    if (tripped) this.enterFallback();
  };

  private readonly handleSourceData = (event: object): void => {
    if (this.disposed) return;
    const sourceId = sourceIdOf(event);
    if (sourceId !== undefined && !this.isBasemapSource(sourceId)) return;
    const sourceDataType = (event as { sourceDataType?: unknown }).sourceDataType;
    if (this.mode === "standard" && (hasTile(event) || sourceDataType === "metadata")) {
      this.successesSinceStyle += 1;
      this.tracker.recordSuccess();
    }
    this.settleIfBasemapLoaded();
  };

  private readonly handleIdle = (): void => {
    if (this.styleReady) this.settle();
  };

  /** idle은 이 화면의 지도 파일이 늦으면 함께 늦어지므로, 배경지도 소스가 모두 로드되면 먼저 알린다. */
  private settleIfBasemapLoaded(): void {
    const map = this.map;
    if (!map || !this.styleReady || this.successesSinceStyle === 0) return;
    for (const sourceId of this.basemapSources) if (!map.isSourceLoaded(sourceId)) return;
    this.settle();
  }

  private settle(): void {
    if (this.disposed || !this.awaitingIdle) return;
    this.awaitingIdle = false;
    this.clearWatchdog();
    this.callbacks.onPhase(this.mode === "fallback" ? "fallback" : "ready");
  }
}

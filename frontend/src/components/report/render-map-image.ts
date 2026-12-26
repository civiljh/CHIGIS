/** 보고서에 넣을 지도 그림 한 장. 보이지 않는 지도를 만들어 다 그려지면 PNG로 바꾸고 지도를 없앤다. */
import type * as MapLibre from "maplibre-gl";
import type { LayerSpecification, MapOptions, StyleSpecification } from "maplibre-gl";
import type { Bounds, Meta, PolygonGeometry } from "@/lib/api";
import { currentLanguage } from "@/lib/i18n/language";
import { AnalysisLayers } from "@/lib/map/analysis-layers";
import { createBlankStyle, loadBasemapStyle, type StyleJson } from "@/lib/map/basemap-style";
import { BASEMAP_STYLE_URL, MAP_FONT_FAMILY } from "@/lib/map/config";
import { findLabelLayerId } from "@/lib/map/controller";
import { warmUpMapFont } from "@/lib/map/font";
import { loadHeritageNames } from "@/lib/map/heritage-names";
import { DEFAULT_OPACITY, LAYER_IDS, REFERENCE_COLORS, type LayerState } from "@/lib/map/layer-specs";
import { registerPmtiles } from "@/lib/map/pmtiles";
import { MAP_PICTURE, pictureBounds, scaleBar, type ScaleBar } from "@/lib/report/map-picture";

export type ReportMapLibre = Pick<typeof MapLibre, "Map" | "addProtocol" | "setWorkerUrl">;

/** layers: 그릴 지도 파일이나 레이어, webgl: 지도를 만들 수 없음, timeout: 정한 시간 초과, load: 그 밖 */
export type MapFailureReason = "layers" | "webgl" | "timeout" | "load";

export type MapImage =
  | {
      status: "ready";
      src: string;
      attribution: string;
      scale: ScaleBar;
      basemapMissing: boolean;
      /** 지정·보호구역의 위치 점이 그려졌는지. 지도 화면처럼 줌이 낮을 때만 보이며, 그때는 기호에 적는다. */
      heritagePoints: boolean;
      /** 시 경계선이 그림에 보이는지. 그때만 경계와 시 밖(색 없음)의 설명을 적는다. */
      boundary: boolean;
    }
  | { status: "failed"; reason: MapFailureReason };

export interface MapImageRequest {
  meta: Meta;
  geometry: PolygonGeometry;
  /** 구역의 둘레 상자와 분석한 주변 거리. 그림의 범위를 정한다. */
  bounds: Bounds;
  bufferM: number;
}

export interface MapImageDeps {
  loadMaplibre?: () => Promise<ReportMapLibre>;
  loadStyle?: (url: string, options: { signal: AbortSignal }) => Promise<StyleJson>;
  warmUpFont?: () => Promise<unknown>;
}

export const MAP_TIMEOUT_MS = 20_000;
/** 배경지도를 기다리는 시간. 이때까지 배경지도만 오지 않으면 단색 배경에 다시 그려 남은 시간 안에 끝낸다. */
export const BASEMAP_WAIT_MS = 12_000;
/** 영어 그림에서 유산의 영어 이름을 기다리는 시간. 넘으면 원래 이름으로 그린다(그림이 통째로 빠지지 않게). */
export const NAMES_WAIT_MS = 8_000;

const ZONE_SOURCE = "chigis-report-zone";
const ZONE_LINE = "chigis-report-zone-line";
/** MapLibre는 CJK 글자를 이 글꼴 목록으로 직접 그린다(지도 화면과 같다). */
const LOCAL_FONTS = `${MAP_FONT_FAMILY}, "Malgun Gothic", "Apple SD Gothic Neo", sans-serif`;

/** 배경지도의 글꼴 서버를 쓰지 않는 분석 자료. 배경지도만 늦는지는 이것들을 받았는지로 가린다. */
const WITHOUT_LABELS: readonly string[] = [
  LAYER_IDS.gridSource,
  LAYER_IDS.excludedSource,
  LAYER_IDS.heritageSource,
  LAYER_IDS.boundarySource,
  ZONE_SOURCE,
];
/**
 * 그림에 그리는 것의 소스. 하나라도 받지 못하면 그림을 넣지 않는다. 하천은 그리지 않는다.
 * 지정유산 위치(이름)는 배경지도의 글꼴 서버를 쓰므로 그 서버가 답하지 않으면 함께 끝나지 않는다.
 */
const REQUIRED_SOURCES: readonly string[] = [...WITHOUT_LABELS, LAYER_IDS.heritagePointsSource];

const failed = (reason: MapFailureReason): MapImage => ({ status: "failed", reason });

/** 지도 화면의 레이어를 그대로 쓰되, 보고서에 싣는 것만 켠다. 선택한 격자는 없다. */
function pictureState(meta: Meta): LayerState {
  return {
    meta,
    view: { kind: "risk", heritageType: "tomb" },
    scale: "classes",
    opacity: DEFAULT_OPACITY,
    references: { designated: true, protection: true, waterways: false, boundary: true },
    selection: null,
  };
}

const ZONE_CASING = `${ZONE_SOURCE}-casing`;

/** 지도 화면에서 고른 구역과 같은 선이다. 안쪽은 칠하지 않는다. 옅은 채움도 등급 색을 옮겨 범례와 다르게 보인다. */
const ZONE_LAYERS: readonly LayerSpecification[] = [
  {
    id: ZONE_CASING,
    type: "line",
    source: ZONE_SOURCE,
    layout: { "line-join": "round" },
    paint: { "line-color": REFERENCE_COLORS.casing, "line-width": 7 },
  },
  {
    id: ZONE_LINE,
    type: "line",
    source: ZONE_SOURCE,
    layout: { "line-join": "round" },
    paint: { "line-color": REFERENCE_COLORS.selection, "line-width": 3.5 },
  },
];

/** 구역은 지정구역 선과 시 경계보다 위에, 지명보다는 아래에 그린다. */
function addZone(map: MapLibre.Map, geometry: PolygonGeometry): void {
  map.addSource(ZONE_SOURCE, {
    type: "geojson",
    data: { type: "Feature", properties: {}, geometry: geometry as never },
  });
  const above = map.getLayer(LAYER_IDS.heritageNames) ? LAYER_IDS.heritageNames : undefined;
  for (const layer of ZONE_LAYERS) map.addLayer(structuredClone(layer), above);
  // 지도 화면은 시 경계를 지명 위에 그리므로 여기서는 구역 선 아래로 옮긴다.
  for (const id of [LAYER_IDS.boundaryCasing, LAYER_IDS.boundary]) map.moveLayer(id, ZONE_CASING);
}

function mapOptions(container: HTMLElement, style: StyleJson, request: MapImageRequest): MapOptions {
  return {
    container,
    style: style as unknown as StyleSpecification,
    bounds: pictureBounds(request.bounds, request.bufferM),
    fitBoundsOptions: { padding: MAP_PICTURE.padding, maxZoom: MAP_PICTURE.maxZoom },
    bearing: 0,
    pitch: 0,
    interactive: false,
    trackResize: false,
    fadeDuration: 0,
    pixelRatio: MAP_PICTURE.pixelRatio,
    // 다 그린 뒤에 그림으로 바꾸려면 마지막 화면이 남아 있어야 한다.
    canvasContextAttributes: { preserveDrawingBuffer: true },
    // 지도 화면과 같은 설정이라 출처 표기의 글자가 같다.
    attributionControl: { compact: false },
    localIdeographFontFamily: LOCAL_FONTS,
  };
}

function hiddenContainer(): HTMLDivElement {
  const container = document.createElement("div");
  Object.assign(container.style, {
    position: "fixed",
    left: "-10000px",
    top: "0",
    width: `${MAP_PICTURE.width}px`,
    height: `${MAP_PICTURE.height}px`,
  });
  container.setAttribute("aria-hidden", "true");
  container.setAttribute("inert", "");
  document.body.appendChild(container);
  return container;
}

/** 지도가 멈춘 뒤에 그림, 출처 표기, 축척을 읽는다. 위험도 색이 빠졌거나 출처가 없으면 싣지 않는다. */
function capture(map: MapLibre.Map, container: HTMLElement): MapImage {
  const drawn = [LAYER_IDS.grid, ZONE_LINE].every((id) => map.getLayer(id));
  const shows = (layer: string) => map.queryRenderedFeatures({ layers: [layer] }).length > 0;
  if (!drawn || !shows(LAYER_IDS.grid)) return failed("layers");
  const attribution = container.querySelector(".maplibregl-ctrl-attrib-inner")?.textContent?.trim();
  if (!attribution) return failed("load");
  try {
    const y = MAP_PICTURE.height / 2;
    const meters = map.unproject([0, y]).distanceTo(map.unproject([MAP_PICTURE.scaleMaxWidth, y]));
    return {
      status: "ready",
      src: map.getCanvas().toDataURL("image/png"),
      attribution,
      scale: scaleBar(meters),
      basemapMissing: false,
      heritagePoints: shows(LAYER_IDS.heritagePoints),
      boundary: shows(LAYER_IDS.boundary),
    };
  } catch (error) {
    console.error("지도를 그림으로 바꾸지 못했습니다.", error);
    return failed("load");
  }
}

/** 지도를 한 번 그린다. 배경지도만 받지 못했으면 `"basemap"`을 돌려준다. */
function paint(
  maplibre: ReportMapLibre,
  style: StyleJson,
  request: MapImageRequest,
  signal: AbortSignal,
  basemapWaitOver?: Promise<void>,
): Promise<MapImage | "basemap"> {
  return new Promise((resolve) => {
    if (signal.aborted) {
      resolve(failed("load"));
      return;
    }
    const basemapSources = Object.keys(style.sources);
    const container = hiddenContainer();
    let map: MapLibre.Map | null = null;
    let layers: AnalysisLayers | null = null;
    let done = false;

    const finish = (result: MapImage | "basemap") => {
      if (done) return;
      done = true;
      signal.removeEventListener("abort", onAbort);
      // 지도의 이벤트를 처리하는 중일 수 있으므로 지도는 처리가 끝난 뒤에 없앤다.
      queueMicrotask(() => {
        layers?.release();
        map?.remove();
        container.remove();
        resolve(result);
      });
    };
    const onAbort = () => finish(failed("load"));
    signal.addEventListener("abort", onAbort, { once: true });

    let active: MapLibre.Map;
    try {
      active = new maplibre.Map(mapOptions(container, style, request));
      map = active;
    } catch (error) {
      console.error("보고서의 지도를 만들지 못했습니다.", error);
      finish(failed("webgl"));
      return;
    }

    active.on("webglcontextlost", () => finish(failed("webgl")));
    active.on("error", (event: object) => {
      const { sourceId } = event as { sourceId?: unknown };
      if (typeof sourceId !== "string") return;
      if (REQUIRED_SOURCES.includes(sourceId)) finish(failed("layers"));
      else if (basemapSources.includes(sourceId)) finish("basemap");
    });
    active.once("style.load", () => {
      if (done) return;
      try {
        layers = new AnalysisLayers(pictureState(request.meta), {
          onHover: () => undefined,
          // 받지 못한 지도 파일은 위의 error 처리에서 소스별로 가린다.
          onTileError: () => undefined,
          onPatternError: (missing) => {
            if (missing) finish(failed("layers"));
          },
        });
        layers.attach(active, findLabelLayerId(active.getStyle().layers));
        addZone(active, request.geometry);
      } catch (error) {
        console.error("지도에 레이어를 넣지 못했습니다.", error);
        finish(failed("layers"));
        return;
      }
      active.on("idle", () => {
        // 받는 중인 것이 있으면 다음에 멈출 때 다시 본다. 받지 못한 것은 error 처리가 먼저 끝낸다.
        if (done || REQUIRED_SOURCES.some((id) => active.getSource(id) && !active.isSourceLoaded(id))) return;
        finish(capture(active, container));
      });
    });

    void basemapWaitOver?.then(() => {
      if (done) return;
      const ours = WITHOUT_LABELS.every((id) => active.getSource(id) && active.isSourceLoaded(id));
      if (ours && basemapSources.some((id) => !active.isSourceLoaded(id))) finish("basemap");
    });
  });
}

/** 화면에 보일 때까지 기다린다. 숨은 탭에서는 `requestAnimationFrame`이 멈춰 지도가 그려지지 않는다. */
function whenVisible(signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal.aborted || document.visibilityState !== "hidden") {
      resolve();
      return;
    }
    const done = () => {
      document.removeEventListener("visibilitychange", check);
      signal.removeEventListener("abort", done);
      resolve();
    };
    const check = () => {
      if (document.visibilityState !== "hidden") done();
    };
    document.addEventListener("visibilitychange", check);
    signal.addEventListener("abort", done);
  });
}

/** 화면에 보이는 동안 `ms`가 지나면 풀린다. 숨었다가 다시 보이면 처음부터 잰다. */
function visibleDelay(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal.aborted) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const stop = () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", restart);
      signal.removeEventListener("abort", stop);
    };
    const restart = () => {
      clearTimeout(timer);
      if (document.visibilityState === "hidden") return;
      timer = setTimeout(() => {
        stop();
        resolve();
      }, ms);
    };
    document.addEventListener("visibilitychange", restart);
    signal.addEventListener("abort", stop);
    restart();
  });
}

/** `task`가 끝나거나, 취소되거나, 화면에 보이는 동안 `ms`가 지나면 풀린다. */
function settledWithin(task: Promise<void>, ms: number, signal: AbortSignal): Promise<void> {
  const cancelled = new Promise<void>((resolve) => {
    if (signal.aborted) resolve();
    else signal.addEventListener("abort", () => resolve(), { once: true });
  });
  return Promise.race([task, visibleDelay(ms, signal), cancelled]);
}

const importMapLibre = (): Promise<ReportMapLibre> => import("maplibre-gl");

async function draw(request: MapImageRequest, signal: AbortSignal, deps: MapImageDeps): Promise<MapImage> {
  let maplibre: ReportMapLibre;
  try {
    maplibre = await (deps.loadMaplibre ?? importMapLibre)();
    // 번들 안에서는 워커 주소를 스스로 찾지 못한다. 지도를 만들기 전에 알려 줘야 한다(map-view.tsx와 같다).
    maplibre.setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString());
    registerPmtiles(maplibre);
  } catch (error) {
    console.error("지도 구성요소를 불러오지 못했습니다.", error);
    return failed("load");
  }

  const basemapWaitOver = visibleDelay(BASEMAP_WAIT_MS, signal);
  // 그림은 한 번만 뜨므로 글꼴을 먼저 받는다. 배경지도가 없어도 지정유산 이름은 그린다.
  const fontReady = (deps.warmUpFont ?? warmUpMapFont)().catch(() => undefined);
  // 영어 그림의 유산 이름표도 한 번에 그려야 하므로 레이어를 만들기 전에 영어 이름을 받는다. 받지 못하면 원래 이름이다.
  const namesReady =
    currentLanguage() === "en" ? settledWithin(loadHeritageNames(), NAMES_WAIT_MS, signal) : undefined;
  let style: StyleJson | null = null;
  try {
    style = await (deps.loadStyle ?? loadBasemapStyle)(BASEMAP_STYLE_URL, { signal });
  } catch (error) {
    if (!signal.aborted) console.warn("배경지도를 받지 못했습니다.", error);
  }
  await fontReady;
  await namesReady;
  if (signal.aborted) return failed("load");

  if (style) {
    const result = await paint(maplibre, style, request, signal, basemapWaitOver);
    if (result !== "basemap") return result;
  }
  const result = await paint(maplibre, createBlankStyle(), request, signal);
  // 단색 배경에는 배경지도 소스가 없어 "basemap"이 나오지 않는다.
  if (result === "basemap") return failed("layers");
  return result.status === "ready" ? { ...result, basemapMissing: true } : result;
}

/**
 * 지도 그림을 만든다. 화면에 보이는 동안 `MAP_TIMEOUT_MS` 안에 끝나지 않으면 넣지 않는다.
 * `signal`을 취소하면 지도를 없앤다(그때의 결과는 쓰지 않는다).
 */
export async function renderMapImage(
  request: MapImageRequest,
  signal: AbortSignal,
  deps: MapImageDeps = {},
): Promise<MapImage> {
  const control = new AbortController();
  const stop = () => control.abort();
  signal.addEventListener("abort", stop, { once: true });
  if (signal.aborted) stop();
  try {
    await whenVisible(control.signal);
    if (control.signal.aborted) return failed("load");
    return await Promise.race([
      visibleDelay(MAP_TIMEOUT_MS, control.signal).then(() => failed("timeout")),
      draw(request, control.signal, deps),
    ]);
  } finally {
    control.abort();
    signal.removeEventListener("abort", stop);
  }
}

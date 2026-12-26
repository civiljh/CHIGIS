/** 분석 결과와 참고 레이어를 지도에 그리고, 마우스 아래 격자의 값과 타일 오류를 알린다. */
import type {
  AllLayoutProperties,
  AllPaintProperties,
  GeoJSONSource,
  GeoJSONSourceSpecification,
  LayerSpecification,
  Map as MapLibreMap,
  MapMouseEvent,
  SourceSpecification,
} from "maplibre-gl";
import type { PolygonGeometry } from "@/lib/api";
import { viewSpecOf } from "@/lib/analysis-view";
import { cellIdOf } from "@/lib/cell-id";
import { currentLanguage, onLanguageChange } from "@/lib/i18n/language";
import { canvasPoint, screenSpot, type ScreenSpot } from "@/lib/map/cursor";
import { loadHeritageNames, useHeritageNamesStore } from "@/lib/map/heritage-names";
import {
  LAYER_IDS,
  LAYER_LIST,
  PATTERN_IDS,
  SOURCE_LIST,
  labelFonts,
  layerSpecs,
  sourceSpecs,
  type LayerState,
} from "@/lib/map/layer-specs";
import type { ReleasableOverlay } from "@/lib/map/overlays";
import { PATTERN_PIXEL_RATIO, dotPattern, hatchPattern, type PatternImage } from "@/lib/map/patterns";
import { messages } from "@/lib/messages";
import { UNCERTAINTY_DOTS } from "@/lib/metrics";

/** 마우스 아래 격자. 값은 지금 보는 지표의 타일 값(소수점 아래를 버린 정수)이다. */
export interface HoverInfo {
  cellId: string;
  value: number;
}

export interface AnalysisLayersCallbacks {
  onHover: (hover: HoverInfo | null) => void;
  /** 지도 파일의 일부를 받지 못했는지 */
  onTileError: (failed: boolean) => void;
  /** 점무늬나 빗금 그림을 지도에 넣지 못했는지. 넣지 못하면 색만으로는 지표를 구별하기 어려워 알려야 한다. */
  onPatternError: (failed: boolean) => void;
}

const PATTERNS: readonly [id: string, draw: () => PatternImage][] = [
  [PATTERN_IDS.dotsDark, () => dotPattern(UNCERTAINTY_DOTS.dark)],
  [PATTERN_IDS.dotsLight, () => dotPattern(UNCERTAINTY_DOTS.light)],
  [PATTERN_IDS.hatch, hatchPattern],
];

/** 무늬 그림을 넣는다. 하나라도 넣지 못하면 false */
function addPatterns(map: MapLibreMap): boolean {
  let complete = true;
  for (const [id, draw] of PATTERNS) {
    if (map.hasImage(id)) continue;
    try {
      // MapLibre는 잘못된 그림에 예외 대신 오류 이벤트를 내기도 하므로 넣은 뒤 다시 확인한다.
      map.addImage(id, draw(), { pixelRatio: PATTERN_PIXEL_RATIO });
    } catch (error) {
      console.error("지도 무늬를 넣지 못했습니다.", id, error);
    }
    if (!map.hasImage(id)) {
      console.error("지도 무늬가 없습니다.", id);
      complete = false;
    }
  }
  return complete;
}

type GeoData = Exclude<GeoJSONSourceSpecification["data"], string>;

function featureCollection(geometry: PolygonGeometry | null): GeoData {
  const features = geometry ? [{ type: "Feature", properties: {}, geometry }] : [];
  return { type: "FeatureCollection", features } as unknown as GeoData;
}

/** 이미 넣은 레이어는 바뀔 수 있는 값만 바꾼다. 같은 값이면 지도는 아무것도 하지 않는다. */
function updateLayer(map: MapLibreMap, layer: LayerSpecification): void {
  for (const [name, value] of Object.entries(layer.paint ?? {})) {
    map.setPaintProperty(layer.id, name as keyof AllPaintProperties, value as never);
  }
  for (const [name, value] of Object.entries(layer.layout ?? {})) {
    map.setLayoutProperty(layer.id, name as keyof AllLayoutProperties, value as never);
  }
  if ("filter" in layer) map.setFilter(layer.id, layer.filter);
}

export class AnalysisLayers implements ReleasableOverlay {
  private state: LayerState;
  private readonly callbacks: AnalysisLayersCallbacks;
  /** 스타일이 바뀌는 동안과 붙기 전에는 null. 이때는 상태만 기억한다. */
  private map: MapLibreMap | null = null;
  private beforeId: string | undefined;
  private fonts: string[] = [];
  private drawnSelection: PolygonGeometry | null = null;
  private pointer: ScreenSpot | null = null;
  private frame: number | null = null;
  private hover: HoverInfo | null = null;
  /** 지도에 넣은 소스의 출처 표기에 쓴 국가유산청의 이름(언어마다 다르다) */
  private attributed: string | null = null;
  /** 언어와 유산의 영어 이름이 바뀌면 다시 그리게 걸어 둔 것들 */
  private unsubscribes: (() => void)[] = [];

  constructor(state: LayerState, callbacks: AnalysisLayersCallbacks) {
    this.state = state;
    this.callbacks = callbacks;
  }

  setState(state: LayerState): void {
    this.state = state;
    this.apply();
    this.scheduleHover();
  }

  attach(map: MapLibreMap, beforeId: string | undefined): void {
    this.release();
    this.map = map;
    this.beforeId = beforeId;
    // 우리 레이어를 넣기 전의 스타일이므로 배경지도의 글꼴만 본다.
    this.fonts = labelFonts(map.getStyle());
    map.on("mousemove", this.handleMouseMove);
    map.on("mouseout", this.handleMouseOut);
    map.on("move", this.handleMove);
    map.on("idle", this.handleIdle);
    map.on("error", this.handleError);
    this.callbacks.onTileError(false);
    this.callbacks.onPatternError(!addPatterns(map));
    this.attributed = null;
    this.unsubscribes = [
      onLanguageChange(() => {
        this.wantNames();
        this.apply();
      }),
      useHeritageNamesStore.subscribe(() => this.apply()),
    ];
    this.wantNames();
    this.apply();
  }

  /** 스타일이 바뀌거나 지도가 사라진다. 다시 붙기 전까지 지도를 건드리지 않는다. */
  release(): void {
    const map = this.map;
    if (!map) return;
    map.off("mousemove", this.handleMouseMove);
    map.off("mouseout", this.handleMouseOut);
    map.off("move", this.handleMove);
    map.off("idle", this.handleIdle);
    map.off("error", this.handleError);
    for (const unsubscribe of this.unsubscribes) unsubscribe();
    this.unsubscribes = [];
    this.map = null;
    this.cancelFrame();
    this.publishHover(null);
  }

  detach(map: MapLibreMap): void {
    this.release();
    // 배경지도를 바꾸는 중이면 이미 지워졌을 수 있어 있는 것만 지운다.
    for (const id of [...LAYER_LIST].reverse()) if (map.getLayer(id)) map.removeLayer(id);
    for (const id of SOURCE_LIST) if (map.getSource(id)) map.removeSource(id);
    for (const id of Object.values(PATTERN_IDS)) if (map.hasImage(id)) map.removeImage(id);
  }

  private apply(): void {
    const map = this.map;
    if (!map) return;
    this.addSources(map);
    // 위 레이어부터 넣어야 아래 것을 바로 위 레이어 밑에 끼울 수 있다.
    let before = this.beforeId;
    for (const layer of layerSpecs(this.state, this.fonts).reverse()) {
      if (map.getLayer(layer.id)) updateLayer(map, layer);
      else map.addLayer(layer, before);
      before = layer.id;
    }
    this.drawSelection(map);
  }

  private addSources(map: MapLibreMap): void {
    if (!map.getSource(LAYER_IDS.selectionSource)) {
      map.addSource(LAYER_IDS.selectionSource, { type: "geojson", data: featureCollection(this.state.selection) });
      this.drawnSelection = this.state.selection;
    }
    if (!this.state.meta) return;
    const specs = Object.entries(sourceSpecs(this.state.meta));
    for (const [id, spec] of specs) if (!map.getSource(id)) map.addSource(id, spec);
    this.relabelAttribution(map, specs);
  }

  /** 언어를 바꾸면 이미 넣은 소스의 출처 표기만 고친다. MapLibre는 `styledata`를 받으면 출처 표기를 다시 모은다. */
  private relabelAttribution(map: MapLibreMap, specs: readonly (readonly [string, SourceSpecification])[]): void {
    const { heritageAttribution } = messages.map;
    if (this.attributed !== null && this.attributed !== heritageAttribution) {
      for (const [id, spec] of specs) {
        const source = map.getSource(id) as { attribution?: string } | undefined;
        if (source && "attribution" in spec) source.attribution = spec.attribution;
      }
      map.fire("styledata", { dataType: "style" });
    }
    this.attributed = heritageAttribution;
  }

  /** 영어 화면이면 유산 이름표에 쓸 영어 이름을 받는다. */
  private wantNames(): void {
    if (currentLanguage() === "en") void loadHeritageNames();
  }

  private drawSelection(map: MapLibreMap): void {
    const { selection } = this.state;
    if (this.drawnSelection === selection) return;
    void (map.getSource(LAYER_IDS.selectionSource) as GeoJSONSource).setData(featureCollection(selection));
    this.drawnSelection = selection;
  }

  private readonly handleMouseMove = (event: MapMouseEvent): void => {
    if (!this.map) return;
    this.pointer = screenSpot(this.map, event.point);
    this.scheduleHover();
  };

  private readonly handleMouseOut = (): void => this.forgetPointer();

  /** 마우스는 그대로인데 지도가 움직였거나 크기가 바뀌었다. 지도 칸 밖이 되었으면 마우스가 나간 것으로 본다. */
  private readonly handleMove = (): void => {
    if (!this.map || !this.pointer) return;
    if (canvasPoint(this.map, this.pointer)) this.scheduleHover();
    else this.forgetPointer();
  };

  /** 지도가 멈춘 뒤에야 도착해 그려지는 타일이 있다. */
  private readonly handleIdle = (): void => this.scheduleHover();

  private forgetPointer(): void {
    this.pointer = null;
    this.cancelFrame();
    this.publishHover(null);
  }

  private readonly handleError = (event: object): void => {
    const { sourceId } = event as { sourceId?: unknown };
    if (typeof sourceId === "string" && SOURCE_LIST.includes(sourceId)) this.callbacks.onTileError(true);
  };

  private scheduleHover(): void {
    if (!this.map || !this.pointer || this.frame !== null) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = null;
      this.publishHover(this.readHover());
    });
  }

  private cancelFrame(): void {
    if (this.frame !== null) cancelAnimationFrame(this.frame);
    this.frame = null;
  }

  private readHover(): HoverInfo | null {
    const spec = viewSpecOf(this.state.view);
    const map = this.map;
    if (!map || !this.pointer || !spec || !map.getLayer(LAYER_IDS.grid)) return null;
    const point = canvasPoint(map, this.pointer);
    if (!point) return null;
    const [feature] = map.queryRenderedFeatures(point, { layers: [LAYER_IDS.grid] });
    const cellId = cellIdOf(feature?.properties);
    const value: unknown = feature?.properties[spec.property];
    return cellId !== null && typeof value === "number" ? { cellId, value } : null;
  }

  private publishHover(hover: HoverInfo | null): void {
    if (hover?.cellId === this.hover?.cellId && hover?.value === this.hover?.value) return;
    this.hover = hover;
    this.callbacks.onHover(hover);
  }
}

/**
 * 위치 맞춤 화면의 그림을 지도에 넣는다. 레이어의 차례는 언제나 같고, 켜지 않은 것은 빈 자료다.
 * 점을 끌어 옮기는 일과 누른 자리에 무엇이 있는지 찾는 일도 여기서 한다(글꼴이 없어 글자 레이어는 쓰지 않는다).
 */
import type {
  GeoJSONSource,
  GeoJSONSourceSpecification,
  LayerSpecification,
  Map as MapLibreMap,
  MapGeoJSONFeature,
  MapMouseEvent,
  MapTouchEvent,
} from "maplibre-gl";
import type { LonLatPair } from "@/lib/api/georef";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import type { ReleasableOverlay } from "@/lib/map/overlays";
import { GRADE_COLORS } from "./grades";
import type { Collection, Feature, MapData } from "./map-data";
import { MARKER_KINDS, MARKER_PIXEL_RATIO, markerImage, markerImageId } from "./markers";

const PREFIX = `${LAYER_ID_PREFIX}georef-`;

/** 자료 이름마다 소스 하나 */
const SOURCES = ["cells", "outline", "grid", "arrows", "pending", "points", "selected", "summits"] as const;
type SourceName = (typeof SOURCES)[number];
export const sourceId = (name: SourceName): string => `${PREFIX}${name}`;

export const LAYER_IDS = {
  cells: `${PREFIX}cells`,
  unknown: `${PREFIX}cells-unknown`,
  outline: `${PREFIX}outline`,
  gridCasing: `${PREFIX}grid-casing`,
  grid: `${PREFIX}grid`,
  arrowsCasing: `${PREFIX}arrows-casing`,
  arrows: `${PREFIX}arrows`,
  pending: `${PREFIX}pending`,
  points: `${PREFIX}points`,
  selected: `${PREFIX}selected`,
  summitsHalo: `${PREFIX}summits-halo`,
  summitsClear: `${PREFIX}summits-clear`,
  summitsOther: `${PREFIX}summits-other`,
} as const;

/** Tailwind의 ink와 accent */
const INK = "#1b262b";
const ACCENT = "#0a6652";
const WHITE = "#ffffff";

const ROUND = { "line-join": "round", "line-cap": "round" } as const;

/** 줌에 따른 기준점 그림의 크기. 멀리서 볼 때 점이 옛 지도와 화살표를 덮지 않게 작게 그린다. 누르고 끄는 거리는 같다. */
const POINT_SIZE: unknown = ["interpolate", ["linear"], ["zoom"], 9, 0.35, 11, 0.7, 12.5, 1];

/** 등급(0–4)마다의 색. 모르는 값은 그리지 않는다. */
const GRADE_COLOR: unknown = [
  "match",
  ["get", "grade"],
  ...GRADE_COLORS.flatMap((color, grade) => [grade, color]),
  GRADE_COLORS[0],
];

const line = (id: string, source: SourceName, paint: Record<string, unknown>): LayerSpecification =>
  ({ id, type: "line", source: sourceId(source), layout: ROUND, paint }) as LayerSpecification;

const circle = (
  id: string,
  source: SourceName,
  paint: Record<string, unknown>,
  filter?: unknown,
): LayerSpecification =>
  ({
    id,
    type: "circle",
    source: sourceId(source),
    paint,
    ...(filter === undefined ? {} : { filter }),
  }) as LayerSpecification;

/** 아래에서 위의 차례 */
export const LAYERS: readonly LayerSpecification[] = [
  {
    id: LAYER_IDS.cells,
    type: "fill",
    source: sourceId("cells"),
    // 모르는 칸도 누를 수 있어야 하므로 지우지 않고 투명하게 둔다.
    paint: { "fill-color": GRADE_COLOR, "fill-opacity": ["case", ["has", "grade"], 0.6, 0] },
  } as LayerSpecification,
  {
    id: LAYER_IDS.unknown,
    type: "line",
    source: sourceId("cells"),
    filter: ["has", "unknown"],
    paint: { "line-color": INK, "line-width": 1, "line-dasharray": [2, 2], "line-opacity": 0.7 },
  } as LayerSpecification,
  line(LAYER_IDS.outline, "outline", { "line-color": INK, "line-width": 1.5, "line-dasharray": [4, 2] }),
  line(LAYER_IDS.gridCasing, "grid", { "line-color": WHITE, "line-width": 4 }),
  line(LAYER_IDS.grid, "grid", { "line-color": ACCENT, "line-width": 1.8, "line-dasharray": [2, 1.5] }),
  line(LAYER_IDS.arrowsCasing, "arrows", { "line-color": WHITE, "line-width": 3.5 }),
  line(LAYER_IDS.arrows, "arrows", { "line-color": INK, "line-width": 1.6 }),
  circle(LAYER_IDS.pending, "pending", {
    "circle-radius": 7,
    "circle-color": "rgba(255, 255, 255, 0.6)",
    "circle-stroke-color": ACCENT,
    "circle-stroke-width": 3,
  }),
  {
    id: LAYER_IDS.points,
    type: "symbol",
    source: sourceId("points"),
    layout: {
      "icon-image": ["concat", `${PREFIX}marker-`, ["get", "kind"]],
      "icon-size": POINT_SIZE,
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  } as LayerSpecification,
  circle(LAYER_IDS.selected, "selected", {
    "circle-radius": 11,
    "circle-color": "rgba(255, 255, 255, 0)",
    "circle-stroke-color": ACCENT,
    "circle-stroke-width": 3,
  }),
  circle(LAYER_IDS.summitsHalo, "summits", {
    "circle-radius": 8.5,
    "circle-color": WHITE,
    "circle-stroke-color": INK,
    "circle-stroke-width": 1,
  }),
  circle(LAYER_IDS.summitsClear, "summits", { "circle-radius": 6, "circle-color": GRADE_COLOR }, ["==", ["get", "clear"], true]),
  circle(
    LAYER_IDS.summitsOther,
    "summits",
    { "circle-radius": 4.5, "circle-color": WHITE, "circle-stroke-color": GRADE_COLOR, "circle-stroke-width": 3 },
    ["==", ["get", "clear"], false],
  ),
];

/** 누른 자리에서 가장 위의 것. 확인 지점 > 기준점 > 칸 */
export type Hit =
  | { kind: "summit"; index: number; position: LonLatPair }
  | { kind: "point"; key: string; position: LonLatPair }
  | { kind: "cell"; index: number };

export interface DragHandlers {
  /** 지금 점을 끌 수 있는가(고치는 중이고 더하는 중이 아님) */
  canDrag(): boolean;
  /** 놓았을 때. 움직이지 않았으면 부르지 않는다. */
  onMoved(key: string, position: LonLatPair): void;
}

export const MOUSE_REACH_PX = 8;
export const TOUCH_REACH_PX = 16;
/** 이보다 적게 움직인 것은 누른 것으로 본다. */
const MOUSE_SLOP_PX = 3;
const TOUCH_SLOP_PX = 8;

type Pointer = MapMouseEvent | MapTouchEvent;

interface Drag {
  key: string;
  start: { x: number; y: number };
  position: LonLatPair;
  moved: boolean;
  touch: boolean;
}

type GeoData = Exclude<GeoJSONSourceSpecification["data"], string>;
const geo = (data: Collection): GeoData => data as unknown as GeoData;

const dataOf = (data: MapData, name: SourceName): Collection => data[name];

/** 끄는 동안의 자료: 끄는 점을 옮기고 고른 고리도 그 점에 둔다(끄는 점은 곧 고른 점이 된다). */
function previewed(data: MapData, key: string, position: LonLatPair): Pick<MapData, "points" | "selected"> {
  const here: Feature = { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: position } };
  return {
    points: {
      ...data.points,
      features: data.points.features.map((feature) =>
        feature.properties["key"] === key ? { ...feature, geometry: here.geometry } : feature,
      ),
    },
    selected: { ...data.selected, features: [here] },
  };
}

const eventPoint = (event: Pointer): { x: number; y: number } => ({ x: event.point.x, y: event.point.y });

const lonLatOf = (event: Pointer): LonLatPair => [event.lngLat.lng, event.lngLat.lat];

export class GeorefOverlay implements ReleasableOverlay {
  /** 붙기 전과 스타일이 바뀌는 동안에는 null */
  private map: MapLibreMap | null = null;
  private drag: Drag | null = null;

  constructor(
    private data: MapData,
    private readonly handlers: DragHandlers,
  ) {}

  setData(data: MapData): void {
    this.data = data;
    if (!this.map) return;
    for (const name of SOURCES) this.map.getSource<GeoJSONSource>(sourceId(name))?.setData(geo(dataOf(data, name)));
  }

  attach(map: MapLibreMap, beforeId: string | undefined): void {
    this.release();
    this.map = map;
    for (const kind of MARKER_KINDS) {
      if (!map.hasImage(markerImageId(kind))) {
        map.addImage(markerImageId(kind), markerImage(kind), { pixelRatio: MARKER_PIXEL_RATIO });
      }
    }
    for (const name of SOURCES) {
      const data = geo(dataOf(this.data, name));
      const source = map.getSource<GeoJSONSource>(sourceId(name));
      if (source) source.setData(data);
      else map.addSource(sourceId(name), { type: "geojson", data });
    }
    for (const layer of LAYERS) if (!map.getLayer(layer.id)) map.addLayer(layer, beforeId);
    map.on("mousedown", this.handleMouseDown);
    map.on("touchstart", this.handleTouchStart);
    map.on("mousemove", this.handleMouseMove);
    map.on("touchmove", this.handleTouchMove);
    map.on("touchend", this.handleTouchEnd);
    map.on("touchcancel", this.handleTouchCancel);
  }

  release(): void {
    this.cancelDrag();
    const map = this.map;
    this.map = null;
    if (!map) return;
    map.off("mousedown", this.handleMouseDown);
    map.off("touchstart", this.handleTouchStart);
    map.off("mousemove", this.handleMouseMove);
    map.off("touchmove", this.handleTouchMove);
    map.off("touchend", this.handleTouchEnd);
    map.off("touchcancel", this.handleTouchCancel);
  }

  detach(map: MapLibreMap): void {
    this.release();
    // 배경지도를 바꾸는 중이면 이미 지워졌을 수 있어 있는 것만 지운다.
    for (const { id } of [...LAYERS].reverse()) if (map.getLayer(id)) map.removeLayer(id);
    for (const name of SOURCES) if (map.getSource(sourceId(name))) map.removeSource(sourceId(name));
  }

  /** 지도 위 좌표를 누른 곳에서 가장 위에 있는 것. 지도가 없으면 null */
  hitAt(position: LonLatPair, reachPx: number = MOUSE_REACH_PX): Hit | null {
    const map = this.map;
    if (!map) return null;
    const at = map.project([position[0], position[1]]);
    const near = (layers: readonly string[]): MapGeoJSONFeature | undefined => this.nearest(layers, at, reachPx);
    const summit = near([LAYER_IDS.summitsClear, LAYER_IDS.summitsOther]);
    if (summit) return { kind: "summit", index: Number(summit.properties["index"]), position: pointOf(summit) };
    const point = near([LAYER_IDS.points]);
    if (point) return { kind: "point", key: String(point.properties["key"]), position: pointOf(point) };
    const cell = map.queryRenderedFeatures([at.x, at.y], { layers: [LAYER_IDS.cells] })[0];
    return cell ? { kind: "cell", index: Number(cell.properties["index"]) } : null;
  }

  /** 그 자리에서 가장 가까운 점의 열쇠. 확인 지점과 겹쳐 있어도 점을 고른다. */
  pointAt(position: LonLatPair, reachPx: number = MOUSE_REACH_PX): string | null {
    if (!this.map) return null;
    const found = this.nearest([LAYER_IDS.points], this.map.project([position[0], position[1]]), reachPx);
    return found ? String(found.properties["key"]) : null;
  }

  private nearest(layers: readonly string[], at: { x: number; y: number }, reach: number): MapGeoJSONFeature | undefined {
    const map = this.map!;
    const found = map.queryRenderedFeatures(
      [
        [at.x - reach, at.y - reach],
        [at.x + reach, at.y + reach],
      ],
      { layers: [...layers] },
    );
    const distance = (feature: MapGeoJSONFeature): number => {
      const projected = map.project(pointOf(feature) as [number, number]);
      return Math.hypot(projected.x - at.x, projected.y - at.y);
    };
    return [...found].sort((a, b) => distance(a) - distance(b))[0];
  }

  private readonly handleMouseDown = (event: MapMouseEvent): void => {
    if (event.originalEvent.button !== 0) return;
    this.startDrag(event, false);
  };

  private readonly handleTouchStart = (event: MapTouchEvent): void => {
    // 두 손가락은 확대·축소다.
    if (event.points.length !== 1) return this.cancelDrag();
    this.startDrag(event, true);
  };

  private startDrag(event: Pointer, touch: boolean): void {
    if (!this.map || !this.handlers.canDrag()) return;
    const found = this.nearest([LAYER_IDS.points], eventPoint(event), touch ? TOUCH_REACH_PX : MOUSE_REACH_PX);
    if (!found) return;
    // 지도를 끄는 것으로 받지 않게 한다.
    event.preventDefault();
    this.cancelDrag();
    this.drag = {
      key: String(found.properties["key"]),
      start: eventPoint(event),
      position: pointOf(found),
      moved: false,
      touch,
    };
    // 지도 밖에서 놓아도 끝낸다.
    window.addEventListener("mouseup", this.finishDrag);
  }

  private readonly handleMouseMove = (event: MapMouseEvent): void => {
    if (this.drag) return this.dragTo(event);
    const map = this.map;
    if (!map) return;
    const over = this.handlers.canDrag() && this.nearest([LAYER_IDS.points], eventPoint(event), MOUSE_REACH_PX);
    map.getCanvas().style.cursor = over ? "move" : "";
  };

  private readonly handleTouchMove = (event: MapTouchEvent): void => {
    if (event.points.length !== 1) return this.cancelDrag();
    if (this.drag) this.dragTo(event);
  };

  private readonly handleTouchEnd = (): void => {
    if (this.drag?.touch) this.finishDrag();
  };

  private readonly handleTouchCancel = (): void => this.cancelDrag();

  private dragTo(event: Pointer): void {
    const drag = this.drag;
    const map = this.map;
    if (!drag || !map) return;
    const { x, y } = eventPoint(event);
    if (!drag.moved && Math.hypot(x - drag.start.x, y - drag.start.y) < (drag.touch ? TOUCH_SLOP_PX : MOUSE_SLOP_PX)) {
      return;
    }
    drag.moved = true;
    drag.position = lonLatOf(event);
    const { points, selected } = previewed(this.data, drag.key, drag.position);
    map.getSource<GeoJSONSource>(sourceId("points"))?.setData(geo(points));
    map.getSource<GeoJSONSource>(sourceId("selected"))?.setData(geo(selected));
  }

  private readonly finishDrag = (): void => {
    const drag = this.drag;
    this.stopDrag();
    if (drag?.moved) this.handlers.onMoved(drag.key, drag.position);
  };

  /** 옮기지 않고 그만두면 그림을 되돌린다. */
  private cancelDrag(): void {
    const drag = this.drag;
    this.stopDrag();
    if (drag?.moved) this.setData(this.data);
  }

  private stopDrag(): void {
    this.drag = null;
    window.removeEventListener("mouseup", this.finishDrag);
  }
}

function pointOf(feature: MapGeoJSONFeature): LonLatPair {
  const { geometry } = feature;
  if (geometry.type !== "Point") throw new Error("점이 아닌 그림입니다.");
  const [lon, lat] = geometry.coordinates;
  return [lon!, lat!];
}

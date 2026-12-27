/**
 * 옛 지도 읽기의 그림을 지도에 넣는다: 100m 칸(벡터 타일), 확실함이 낮은 칸의 빗금, 기호 점, 고른 칸의
 * 테두리. 땅은 불투명하게 칠해 범례의 색과 같게 하고, 배경지도의 선과 땅 이름 아래에 둔다.
 */
import type {
  ExpressionSpecification,
  GeoJSONSource,
  GeoJSONSourceSpecification,
  LayerSpecification,
  Map as MapLibreMap,
  VectorSourceSpecification,
} from "maplibre-gl";
import type { LonLatPair } from "@/lib/api/georef";
import type { OldmapResult, OldmapTiles } from "@/lib/api/oldmap";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import type { ReleasableOverlay } from "@/lib/map/overlays";
import { pmtilesUrl } from "@/lib/map/pmtiles";
import { CHANGE_COLORS, CLASS_COLORS, COVER_COLORS } from "./colors";
import type { Cell } from "./grid";
import { HATCH_ID, HATCH_PIXEL_RATIO, lowHatch } from "./patterns";
import { SYMBOL_PIXEL_RATIO, symbolImage, symbolImageId } from "./symbols";

const PREFIX = `${LAYER_ID_PREFIX}oldmap-`;

export const SOURCE_IDS = {
  land: `${PREFIX}land`,
  symbols: `${PREFIX}symbols`,
  picked: `${PREFIX}picked`,
} as const;

export const LAYER_IDS = {
  land: `${PREFIX}land`,
  hatch: `${PREFIX}hatch`,
  symbols: `${PREFIX}symbols`,
  pickedCasing: `${PREFIX}picked-casing`,
  picked: `${PREFIX}picked`,
  ring: `${PREFIX}picked-ring`,
} as const;

/** 보는 지도: 옛 땅 쓰임, 지금의 땅, 변화 */
export type Mode = "old" | "now" | "change";
export type TileKind = "land" | "symbols";

/** 타일의 속성. `c`는 확실함이 '높음'(3)인 칸에만 있다. */
export interface CellValues {
  k: number;
  l: number;
  n: number;
  c: number | null;
}

export interface OldmapView {
  result: OldmapResult;
  mode: Mode;
  symbols: boolean;
  picked: Cell | null;
}

/** 지도의 점을 눌렀을 때: 그 칸의 값, 칸이 없음, 아직 받는 중 */
export type Lookup = CellValues | "none" | "waiting";

const INK = "#1b262b";
const WHITE = "#ffffff";
const CLEAR = "rgba(0, 0, 0, 0)";
/** 이보다 가까이 보면 칸이 커져 고리가 필요 없다. */
const RING_MAX_ZOOM = 13;
/** 기호 점은 줌 12부터 타일에 있다. */
export const SYMBOL_MIN_ZOOM = 12;

/** `번호 → 색`. 번호는 문서 목록의 차례(`c`는 ID)이고 색은 ID로 고른다. */
function match(property: string, colors: readonly (readonly [number, string])[]): ExpressionSpecification {
  return ["match", ["get", property], ...colors.flatMap(([code, color]) => [code, color]), CLEAR] as unknown as ExpressionSpecification;
}

export function fillColor(result: OldmapResult, mode: Mode): ExpressionSpecification {
  if (mode === "old") return match("k", result.classes.map((item, index) => [index, CLASS_COLORS[item.id]]));
  if (mode === "now") return match("n", result.covers.map((item, index) => [index, COVER_COLORS[item.id]]));
  const change = match("c", result.changes.map((item) => [item.id, CHANGE_COLORS[item.id]]));
  // `c`가 없는 칸은 판단하지 않은 것이므로 칠하지 않는다("그대로"가 아니다). 누를 수는 있다.
  return ["case", ["has", "c"], change, CLEAR];
}

/** 확실함은 옛 땅 쓰임을 읽은 것의 값이라 그 지도에서만 빗금을 보인다. */
const hatchVisibility = (mode: Mode): "visible" | "none" => (mode === "old" ? "visible" : "none");

const escapeHtml = (value: string): string => value.replace(/[&<>"']/g, (mark) => `&#${mark.charCodeAt(0)};`);
/**
 * 지도 위 출처는 첫 화면의 지도처럼 짧게 적는다. 전체 문장은 좁은 화면에서 지도를 거의 덮으며, "출처"
 * 묶음에 모두 보인다. 결과의 첫 문장은 옛 지도의 출처다(`chigis.oldmap.build.SOURCE_IDS`의 차례).
 */
const MAP_ATTRIBUTION = "© ESA WorldCover 2021 | Copernicus DEM | © OpenStreetMap contributors";
const attributionOf = (result: OldmapResult): string =>
  `${escapeHtml(result.attribution[0] ?? "")} | ${MAP_ATTRIBUTION}`;

export const tileUrl = (name: "oldmap" | "oldmap-symbols", tiles: OldmapTiles): string =>
  `/tiles/${name}.pmtiles?v=${tiles.sha256.slice(0, 12)}`;

function vectorSource(url: string, tiles: OldmapTiles, attribution: string): VectorSourceSpecification {
  return {
    type: "vector",
    url: pmtilesUrl(url),
    minzoom: tiles.min_zoom,
    maxzoom: tiles.max_zoom,
    bounds: [...tiles.bounds],
    attribution,
  };
}

/**
 * 땅을 넣을 자리: 배경지도의 마지막 면 바로 위. 그 위의 선(도로, 경계)과 지명은 칸 위에 그려진다.
 * 면이 없으면 `fallback`
 */
export function underLinesId(layers: readonly { id: string; type: string }[], fallback: string | undefined): string | undefined {
  let last = -1;
  layers.forEach((layer, index) => {
    const shape = layer.type === "fill" || layer.type === "background";
    if (shape && !layer.id.startsWith(LAYER_ID_PREFIX)) last = index;
  });
  return layers[last + 1]?.id ?? fallback;
}

type GeoData = Exclude<GeoJSONSourceSpecification["data"], string>;

function pickedData(cell: Cell | null): GeoData {
  const features = cell
    ? [
        { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [cell.ring] } },
        { type: "Feature", properties: {}, geometry: { type: "Point", coordinates: cell.center } },
      ]
    : [];
  return { type: "FeatureCollection", features } as unknown as GeoData;
}

const symbolLayer = (result: OldmapResult, visible: boolean): LayerSpecification =>
  ({
    id: LAYER_IDS.symbols,
    type: "symbol",
    source: SOURCE_IDS.symbols,
    "source-layer": result.symbol_tiles.layer,
    minzoom: SYMBOL_MIN_ZOOM,
    layout: {
      visibility: visible ? "visible" : "none",
      "icon-image": [
        "match",
        ["get", "k"],
        ...result.symbols.flatMap((item, index) => [index, symbolImageId(item.id)]),
        "",
      ],
      // 멀리서 볼 때 점이 칸의 색을 덮지 않게 작게 그린다.
      "icon-size": ["interpolate", ["linear"], ["zoom"], 12, 0.5, 14, 0.9, 16, 1.2],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  }) as unknown as LayerSpecification;

const PICKED_LAYERS: readonly LayerSpecification[] = [
  {
    id: LAYER_IDS.pickedCasing,
    type: "line",
    source: SOURCE_IDS.picked,
    filter: ["==", ["geometry-type"], "Polygon"],
    paint: { "line-color": WHITE, "line-width": 5 },
  } as LayerSpecification,
  {
    id: LAYER_IDS.picked,
    type: "line",
    source: SOURCE_IDS.picked,
    filter: ["==", ["geometry-type"], "Polygon"],
    paint: { "line-color": INK, "line-width": 2 },
  } as LayerSpecification,
  {
    id: LAYER_IDS.ring,
    type: "circle",
    source: SOURCE_IDS.picked,
    filter: ["==", ["geometry-type"], "Point"],
    maxzoom: RING_MAX_ZOOM,
    paint: { "circle-radius": 9, "circle-color": CLEAR, "circle-stroke-color": INK, "circle-stroke-width": 2 },
  } as LayerSpecification,
];

export class OldmapOverlay implements ReleasableOverlay {
  /** 붙기 전과 스타일이 바뀌는 동안에는 null */
  private map: MapLibreMap | null = null;
  private beforeId: string | undefined;

  constructor(
    private view: OldmapView,
    private readonly onTileError: (kind: TileKind, failed: boolean) => void,
  ) {}

  setView(view: OldmapView): void {
    const previous = this.view;
    this.view = view;
    const map = this.map;
    if (!map) return;
    if (map.getLayer(LAYER_IDS.land) && (view.mode !== previous.mode || view.result !== previous.result)) {
      map.setPaintProperty(LAYER_IDS.land, "fill-color", fillColor(view.result, view.mode));
    }
    if (map.getLayer(LAYER_IDS.hatch)) map.setLayoutProperty(LAYER_IDS.hatch, "visibility", hatchVisibility(view.mode));
    if (map.getLayer(LAYER_IDS.symbols)) {
      map.setLayoutProperty(LAYER_IDS.symbols, "visibility", view.symbols ? "visible" : "none");
    }
    map.getSource<GeoJSONSource>(SOURCE_IDS.picked)?.setData(pickedData(view.picked));
    if (view.result !== previous.result) this.relabel(map);
  }

  attach(map: MapLibreMap, beforeId: string | undefined): void {
    this.release();
    this.map = map;
    this.beforeId = beforeId;
    map.on("error", this.handleError);
    if (!map.hasImage(HATCH_ID)) map.addImage(HATCH_ID, lowHatch(), { pixelRatio: HATCH_PIXEL_RATIO });
    for (const { id } of this.view.result.symbols) {
      if (!map.hasImage(symbolImageId(id))) {
        map.addImage(symbolImageId(id), symbolImage(id), { pixelRatio: SYMBOL_PIXEL_RATIO });
      }
    }
    this.addLand(map);
    this.addSymbols(map);
    // 칸 타일보다 멀면 아무것도 보이지 않는다. 처음 화면과 "전체 보기"도 이 줌에서 멈춘다.
    map.setMinZoom(this.view.result.land_tiles.min_zoom);
    if (!map.getSource(SOURCE_IDS.picked)) {
      map.addSource(SOURCE_IDS.picked, { type: "geojson", data: pickedData(this.view.picked) });
    }
    for (const layer of PICKED_LAYERS) if (!map.getLayer(layer.id)) map.addLayer(layer, beforeId);
  }

  private addLand(map: MapLibreMap): void {
    const { result, mode } = this.view;
    this.onTileError("land", false);
    if (!map.getSource(SOURCE_IDS.land)) {
      const url = tileUrl("oldmap", result.land_tiles);
      map.addSource(SOURCE_IDS.land, vectorSource(url, result.land_tiles, attributionOf(result)));
    }
    const at = underLinesId(map.getStyle().layers, this.beforeId);
    const common = { type: "fill", source: SOURCE_IDS.land, "source-layer": result.land_tiles.layer };
    if (!map.getLayer(LAYER_IDS.land)) {
      const paint = { "fill-color": fillColor(result, mode), "fill-antialias": false };
      map.addLayer({ ...common, id: LAYER_IDS.land, paint } as LayerSpecification, at);
    }
    if (!map.getLayer(LAYER_IDS.hatch)) {
      const hatch = {
        ...common,
        id: LAYER_IDS.hatch,
        filter: ["==", ["get", "l"], 1],
        layout: { visibility: hatchVisibility(mode) },
        paint: { "fill-pattern": HATCH_ID },
      };
      map.addLayer(hatch as unknown as LayerSpecification, at);
    }
  }

  private addSymbols(map: MapLibreMap): void {
    const { result, symbols } = this.view;
    this.onTileError("symbols", false);
    if (!map.getSource(SOURCE_IDS.symbols)) {
      const url = tileUrl("oldmap-symbols", result.symbol_tiles);
      map.addSource(SOURCE_IDS.symbols, vectorSource(url, result.symbol_tiles, attributionOf(result)));
    }
    if (map.getLayer(LAYER_IDS.symbols)) return;
    // 다시 받을 때도 고른 칸의 테두리 아래에 둔다.
    const before = map.getLayer(LAYER_IDS.pickedCasing) ? LAYER_IDS.pickedCasing : this.beforeId;
    map.addLayer(symbolLayer(result, symbols), before);
  }

  /** 받지 못한 지도 파일을 처음부터 다시 받는다. */
  reload(kind: TileKind): void {
    const map = this.map;
    if (!map) return;
    const layers = kind === "land" ? [LAYER_IDS.hatch, LAYER_IDS.land] : [LAYER_IDS.symbols];
    for (const id of layers) if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(SOURCE_IDS[kind])) map.removeSource(SOURCE_IDS[kind]);
    if (kind === "land") this.addLand(map);
    else this.addSymbols(map);
  }

  /** 지도 위 좌표의 칸 */
  lookup(position: LonLatPair): Lookup {
    const map = this.map;
    if (!map?.getLayer(LAYER_IDS.land)) return "waiting";
    const at = map.project([position[0], position[1]]);
    const found = map.queryRenderedFeatures([at.x, at.y], { layers: [LAYER_IDS.land] })[0];
    if (!found) return map.isSourceLoaded(SOURCE_IDS.land) ? "none" : "waiting";
    const { k, l, n, c } = found.properties as Record<string, unknown>;
    return { k: Number(k), l: Number(l), n: Number(n), c: c === undefined || c === null ? null : Number(c) };
  }

  release(): void {
    this.map?.off("error", this.handleError);
    this.map = null;
  }

  detach(map: MapLibreMap): void {
    this.release();
    // 배경지도를 바꾸는 중이면 이미 지워졌을 수 있어 있는 것만 지운다.
    for (const id of Object.values(LAYER_IDS)) if (map.getLayer(id)) map.removeLayer(id);
    for (const id of Object.values(SOURCE_IDS)) if (map.getSource(id)) map.removeSource(id);
  }

  /** 언어를 바꿔 다시 받은 결과: 타일은 그대로 두고 출처 표기만 고친다. */
  private relabel(map: MapLibreMap): void {
    const attribution = attributionOf(this.view.result);
    let changed = false;
    for (const id of [SOURCE_IDS.land, SOURCE_IDS.symbols]) {
      const source = map.getSource(id) as { attribution?: string } | undefined;
      if (!source || source.attribution === attribution) continue;
      source.attribution = attribution;
      changed = true;
    }
    if (changed) map.fire("styledata", { dataType: "style" });
  }

  private readonly handleError = (event: object): void => {
    const { sourceId } = event as { sourceId?: unknown };
    if (sourceId === SOURCE_IDS.land) this.onTileError("land", true);
    if (sourceId === SOURCE_IDS.symbols) this.onTileError("symbols", true);
  };
}

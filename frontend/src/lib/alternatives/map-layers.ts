/**
 * 대안 화면 지도의 구역: 고른 대안은 지도 화면의 구역처럼 진한 선, 다른 대안은 가는 회색 선.
 * 면은 칠하지 않는다(안쪽의 위험도 색이 보여야 한다).
 */
import type { GeoJSONSource, GeoJSONSourceSpecification, LayerSpecification, Map as MapLibreMap } from "maplibre-gl";
import type { PolygonGeometry } from "@/lib/api";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import type { ReleasableOverlay } from "@/lib/map/overlays";

export interface AlternativeLayerState {
  selected: readonly PolygonGeometry[];
  others: readonly PolygonGeometry[];
}

/** 선의 색과 굵기. 범례도 같은 값을 쓴다. */
export const SELECTED_LINE = { color: "#0a6652", width: 3.5, casing: 7 } as const;
export const OTHER_LINE = { color: "#4a5a61", width: 1.2, casing: 3.2 } as const;

export const ALTERNATIVE_SOURCE_ID = `${LAYER_ID_PREFIX}alternative-zones`;
export const ALTERNATIVE_LAYER_IDS = [
  `${LAYER_ID_PREFIX}alternative-zones-casing`,
  `${LAYER_ID_PREFIX}alternative-zones-line`,
] as const;

const bySelection = <T extends string | number>(selected: T, other: T): ["case", ["get", "selected"], T, T] => [
  "case",
  ["get", "selected"],
  selected,
  other,
];

const [CASING_ID, LINE_ID] = ALTERNATIVE_LAYER_IDS;
const ROUND = { "line-join": "round", "line-cap": "round" } as const;

const LAYERS: readonly LayerSpecification[] = [
  {
    id: CASING_ID,
    type: "line",
    source: ALTERNATIVE_SOURCE_ID,
    layout: ROUND,
    paint: { "line-color": "#ffffff", "line-width": bySelection(SELECTED_LINE.casing, OTHER_LINE.casing) },
  },
  {
    id: LINE_ID,
    type: "line",
    source: ALTERNATIVE_SOURCE_ID,
    layout: ROUND,
    paint: {
      "line-color": bySelection(SELECTED_LINE.color, OTHER_LINE.color),
      "line-width": bySelection(SELECTED_LINE.width, OTHER_LINE.width),
    },
  },
];

type GeoData = Exclude<GeoJSONSourceSpecification["data"], string>;

function featureCollection({ selected, others }: AlternativeLayerState): GeoData {
  const feature = (chosen: boolean) => (geometry: PolygonGeometry) => ({
    type: "Feature",
    properties: { selected: chosen },
    geometry,
  });
  // 고른 대안을 마지막에 그려 다른 선에 가려지지 않게 한다.
  const features = [...others.map(feature(false)), ...selected.map(feature(true))];
  return { type: "FeatureCollection", features } as unknown as GeoData;
}

export class AlternativeLayers implements ReleasableOverlay {
  private state: AlternativeLayerState;
  /** 붙기 전과 스타일이 바뀌는 동안에는 null */
  private map: MapLibreMap | null = null;

  constructor(state: AlternativeLayerState) {
    this.state = state;
  }

  setState(state: AlternativeLayerState): void {
    this.state = state;
    this.map?.getSource<GeoJSONSource>(ALTERNATIVE_SOURCE_ID)?.setData(featureCollection(state));
  }

  attach(map: MapLibreMap, beforeId: string | undefined): void {
    this.map = map;
    const data = featureCollection(this.state);
    const source = map.getSource<GeoJSONSource>(ALTERNATIVE_SOURCE_ID);
    if (source) source.setData(data);
    else map.addSource(ALTERNATIVE_SOURCE_ID, { type: "geojson", data });
    for (const layer of LAYERS) if (!map.getLayer(layer.id)) map.addLayer(layer, beforeId);
  }

  release(): void {
    this.map = null;
  }

  detach(map: MapLibreMap): void {
    this.release();
    for (const { id } of [...LAYERS].reverse()) if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(ALTERNATIVE_SOURCE_ID)) map.removeSource(ALTERNATIVE_SOURCE_ID);
  }
}

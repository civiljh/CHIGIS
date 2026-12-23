/** 저장한 구역을 지도에 그린다. 개발 구역 패널이 닫혀 있어도 보인다. */
import type { GeoJSONSource, GeoJSONSourceSpecification, LayerSpecification, Map as MapLibreMap } from "maplibre-gl";
import type { PolygonGeometry } from "@/lib/api";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import type { ReleasableOverlay } from "@/lib/map/overlays";

export interface ZoneLayerState {
  zones: readonly { id: string; geometry: PolygonGeometry }[];
  selectedId: string | null;
  /** 지금 고치는 구역. 편집 도구가 그리므로 뺀다. */
  hiddenId: string | null;
}

export const ZONE_SOURCE_ID = `${LAYER_ID_PREFIX}zones`;
export const ZONE_LAYER_IDS = [
  `${LAYER_ID_PREFIX}zones-casing`,
  `${LAYER_ID_PREFIX}zones-line`,
] as const;

/** Tailwind의 accent 색. 위험도 색과 겹치지 않는 진한 청록 */
const ZONE_COLOR = "#0a6652";

const bySelection = (selected: number, other: number): ["case", ["get", "selected"], number, number] => [
  "case",
  ["get", "selected"],
  selected,
  other,
];

const [CASING_ID, LINE_ID] = ZONE_LAYER_IDS;
const ROUND = { "line-join": "round", "line-cap": "round" } as const;

/**
 * 아래에서 위 순서: 바깥쪽 밝은 테두리, 선.
 * 면은 칠하지 않는다. 옅게 칠해도 안쪽의 위험도 등급 색이 옆 등급과 구별되지 않는다.
 */
const LAYERS: readonly LayerSpecification[] = [
  {
    id: CASING_ID,
    type: "line",
    source: ZONE_SOURCE_ID,
    layout: ROUND,
    paint: { "line-color": "#ffffff", "line-width": bySelection(7, 4.5) },
  },
  {
    id: LINE_ID,
    type: "line",
    source: ZONE_SOURCE_ID,
    layout: ROUND,
    paint: { "line-color": ZONE_COLOR, "line-width": bySelection(3.5, 2) },
  },
];

type GeoData = Exclude<GeoJSONSourceSpecification["data"], string>;

function featureCollection({ zones, selectedId, hiddenId }: ZoneLayerState): GeoData {
  const features = zones
    .filter((zone) => zone.id !== hiddenId)
    // 선택한 구역을 마지막에 그린다.
    .sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId))
    .map((zone) => ({ type: "Feature", properties: { selected: zone.id === selectedId }, geometry: zone.geometry }));
  return { type: "FeatureCollection", features } as unknown as GeoData;
}

export class ZoneLayers implements ReleasableOverlay {
  private state: ZoneLayerState;
  /** 붙기 전과 스타일이 바뀌는 동안에는 null */
  private map: MapLibreMap | null = null;

  constructor(state: ZoneLayerState) {
    this.state = state;
  }

  setState(state: ZoneLayerState): void {
    this.state = state;
    this.map?.getSource<GeoJSONSource>(ZONE_SOURCE_ID)?.setData(featureCollection(state));
  }

  attach(map: MapLibreMap, beforeId: string | undefined): void {
    this.map = map;
    const data = featureCollection(this.state);
    if (map.getSource(ZONE_SOURCE_ID)) map.getSource<GeoJSONSource>(ZONE_SOURCE_ID)!.setData(data);
    else map.addSource(ZONE_SOURCE_ID, { type: "geojson", data });
    for (const layer of LAYERS) if (!map.getLayer(layer.id)) map.addLayer(layer, beforeId);
  }

  release(): void {
    this.map = null;
  }

  detach(map: MapLibreMap): void {
    this.release();
    // 배경지도를 바꾸는 중이면 이미 지워졌을 수 있어 있는 것만 지운다.
    for (const { id } of [...LAYERS].reverse()) if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(ZONE_SOURCE_ID)) map.removeSource(ZONE_SOURCE_ID);
  }
}

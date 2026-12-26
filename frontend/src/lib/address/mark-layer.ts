/**
 * 고른 주소의 자리를 지도에 그린다. 자리를 아는 정도가 눈으로 구별되게 한다:
 * 출입구는 점, 건물 근처는 점과 원, 어림한 자리는 원만(가운데 점 없음), 범위만 알면 네모만.
 * 색은 진한 글자색(ink)과 흰 테두리만 쓰고 면은 칠하지 않는다. 아래의 등급 색이 달라 보이지 않게 한다.
 */
import type { GeoJSONSource, GeoJSONSourceSpecification, LayerSpecification, Map as MapLibreMap } from "maplibre-gl";
import type { LonLat } from "@/lib/api";
import type { AddressPlace } from "@/lib/api/addresses";
import { LAYER_ID_PREFIX } from "@/lib/map/layer-specs";
import type { ReleasableOverlay } from "@/lib/map/overlays";
import { boundsOf, rectangleAround } from "@/lib/zone/geometry";

export const MARK_SOURCE_ID = `${LAYER_ID_PREFIX}address`;
export const MARK_LAYER_IDS = [
  `${LAYER_ID_PREFIX}address-casing`,
  `${LAYER_ID_PREFIX}address-line`,
  `${LAYER_ID_PREFIX}address-point`,
] as const;

const [CASING_ID, LINE_ID, POINT_ID] = MARK_LAYER_IDS;
/** globals.css의 `ink` */
const INK = "#1b262b";
const WHITE = "#ffffff";
/** 4의 배수라 원의 동서남북 끝이 꼭짓점이 된다. */
const CIRCLE_STEPS = 96;

/** 아래에서 위 순서: 흰 테두리, 점선, 점. 점선의 빈 곳에 흰 테두리가 비친다. */
const LAYERS: readonly LayerSpecification[] = [
  {
    id: CASING_ID,
    type: "line",
    source: MARK_SOURCE_ID,
    paint: { "line-color": WHITE, "line-width": 5 },
  },
  {
    id: LINE_ID,
    type: "line",
    source: MARK_SOURCE_ID,
    paint: { "line-color": INK, "line-width": 2, "line-dasharray": [3, 2] },
  },
  {
    id: POINT_ID,
    type: "circle",
    source: MARK_SOURCE_ID,
    filter: ["==", ["geometry-type"], "Point"],
    paint: {
      "circle-color": INK,
      "circle-radius": 6,
      "circle-stroke-color": WHITE,
      "circle-stroke-width": 2.5,
    },
  },
];

type GeoData = Exclude<GeoJSONSourceSpecification["data"], string>;
type Ring = [number, number][];
type MarkFeature =
  | { type: "Feature"; properties: Record<string, never>; geometry: { type: "Point"; coordinates: [number, number] } }
  | { type: "Feature"; properties: Record<string, never>; geometry: { type: "Polygon"; coordinates: Ring[] } };

/** 가운데에서 `radiusM`(m) 떨어진 원의 고리. 미터를 경위도로 바꾸는 방법은 구역의 사각형과 같다. */
export function circleRing(center: LonLat, radiusM: number): Ring {
  const [west, south, east, north] = boundsOf(rectangleAround(center, radiusM * 2, radiusM * 2));
  const halfLon = (east - west) / 2;
  const halfLat = (north - south) / 2;
  return Array.from({ length: CIRCLE_STEPS + 1 }, (_, step) => {
    const angle = (2 * Math.PI * (step % CIRCLE_STEPS)) / CIRCLE_STEPS;
    return [center.lon + halfLon * Math.cos(angle), center.lat + halfLat * Math.sin(angle)];
  });
}

function polygon(ring: Ring): MarkFeature {
  return { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [ring] } };
}

function markFeatures(place: AddressPlace): MarkFeature[] {
  const [west, south, east, north] = place.bounds;
  if (place.source === "area") {
    return [
      polygon([
        [west, south],
        [east, south],
        [east, north],
        [west, north],
        [west, south],
      ]),
    ];
  }
  if (place.lon === null || place.lat === null) return [];
  const center = { lon: place.lon, lat: place.lat };
  const features: MarkFeature[] = [];
  if (place.within_m !== null) features.push(polygon(circleRing(center, place.within_m)));
  if (place.source !== "estimate") {
    features.push({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: [center.lon, center.lat] } });
  }
  return features;
}

export function markData(place: AddressPlace | null): GeoData {
  const features = place ? markFeatures(place) : [];
  return { type: "FeatureCollection", features } as unknown as GeoData;
}

export class AddressMarkLayer implements ReleasableOverlay {
  private place: AddressPlace | null;
  /** 붙기 전과 스타일이 바뀌는 동안에는 null */
  private map: MapLibreMap | null = null;

  constructor(place: AddressPlace | null) {
    this.place = place;
  }

  setPlace(place: AddressPlace | null): void {
    this.place = place;
    this.map?.getSource<GeoJSONSource>(MARK_SOURCE_ID)?.setData(markData(place));
  }

  attach(map: MapLibreMap, beforeId: string | undefined): void {
    this.map = map;
    const data = markData(this.place);
    if (map.getSource(MARK_SOURCE_ID)) map.getSource<GeoJSONSource>(MARK_SOURCE_ID)!.setData(data);
    else map.addSource(MARK_SOURCE_ID, { type: "geojson", data });
    for (const layer of LAYERS) if (!map.getLayer(layer.id)) map.addLayer(layer, beforeId);
  }

  release(): void {
    this.map = null;
  }

  detach(map: MapLibreMap): void {
    this.release();
    // 배경지도를 바꾸는 중이면 이미 지워졌을 수 있어 있는 것만 지운다.
    for (const { id } of [...LAYERS].reverse()) if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(MARK_SOURCE_ID)) map.removeSource(MARK_SOURCE_ID);
  }
}

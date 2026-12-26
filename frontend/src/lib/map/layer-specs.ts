/** 분석 결과와 참고 레이어의 소스·레이어 정의. 지도를 다루지 않는다. 글(출처 표기, 유산 이름표)은 지금 언어를 따른다. */
import type {
  ExpressionSpecification,
  LayerSpecification,
  SourceSpecification,
  StyleSpecification,
} from "maplibre-gl";
import type { Meta, PolygonGeometry, ZoneKind } from "@/lib/api";
import { viewSpecOf, type AnalysisView, type ColorScale } from "@/lib/analysis-view";
import { currentLanguage } from "@/lib/i18n/language";
import { classColorExpression, continuousColorExpression } from "@/lib/map/expressions";
import { useHeritageNamesStore } from "@/lib/map/heritage-names";
import { pmtilesUrl } from "@/lib/map/pmtiles";
import { messages } from "@/lib/messages";
import { metricOf, PALETTES } from "@/lib/metrics";

export interface ReferenceVisibility {
  designated: boolean;
  protection: boolean;
  waterways: boolean;
  boundary: boolean;
}

export interface LayerState {
  /** 분석 정보를 받기 전에는 선택한 격자만 그린다. */
  meta: Meta | null;
  view: AnalysisView;
  scale: ColorScale;
  opacity: number;
  references: ReferenceVisibility;
  selection: PolygonGeometry | null;
}

/** 이 화면이 지도에 넣는 소스·레이어·무늬의 이름은 모두 `chigis-`로 시작한다. */
export const LAYER_ID_PREFIX = "chigis-";

export const LAYER_IDS = {
  gridSource: "chigis-grid",
  excludedSource: "chigis-excluded",
  waterwaysSource: "chigis-waterways",
  heritageSource: "chigis-heritage",
  heritagePointsSource: "chigis-heritage-points",
  boundarySource: "chigis-boundary",
  selectionSource: "chigis-selection",

  grid: "chigis-grid",
  dots: "chigis-grid-dots",
  excluded: "chigis-excluded",
  waterways: "chigis-waterways",
  protectionCasing: "chigis-protection-casing",
  protection: "chigis-protection",
  designatedCasing: "chigis-designated-casing",
  designated: "chigis-designated",
  heritagePoints: "chigis-heritage-points",
  heritageNames: "chigis-heritage-names",
  boundaryCasing: "chigis-boundary-casing",
  boundary: "chigis-boundary",
  selectionCasing: "chigis-selection-casing",
  selection: "chigis-selection",
} as const;

/** 넣는 레이어 전부(아래에서 위). 지울 때 쓴다. */
export const LAYER_LIST: readonly string[] = [
  LAYER_IDS.grid,
  LAYER_IDS.dots,
  LAYER_IDS.excluded,
  LAYER_IDS.waterways,
  LAYER_IDS.protectionCasing,
  LAYER_IDS.protection,
  LAYER_IDS.designatedCasing,
  LAYER_IDS.designated,
  LAYER_IDS.heritagePoints,
  LAYER_IDS.heritageNames,
  LAYER_IDS.boundaryCasing,
  LAYER_IDS.boundary,
  LAYER_IDS.selectionCasing,
  LAYER_IDS.selection,
];

export const SOURCE_LIST: readonly string[] = [
  LAYER_IDS.gridSource,
  LAYER_IDS.excludedSource,
  LAYER_IDS.waterwaysSource,
  LAYER_IDS.heritageSource,
  LAYER_IDS.heritagePointsSource,
  LAYER_IDS.boundarySource,
  LAYER_IDS.selectionSource,
];

export const PATTERN_IDS = {
  dotsDark: "chigis-dots-dark",
  dotsLight: "chigis-dots-light",
  hatch: "chigis-hatch",
} as const;

/** 지도 기호의 색. 범례의 작은 기호가 같은 값을 쓴다. */
export const REFERENCE_COLORS = {
  outline: "#1b262b",
  casing: "#ffffff",
  waterway: "#2d6f99",
  boundary: "#4a5a61",
  selection: "#0a6652",
} as const;

/** 기본 불투명도. 점무늬는 이 값까지는 진하게, 더 낮추면 함께 옅어진다. */
export const DEFAULT_OPACITY = 0.72;

const ATTRIBUTION = {
  osm: "© OpenStreetMap contributors",
  dem: "Copernicus DEM",
  landcover: "© ESA WorldCover 2021",
} as const;

export function sourceSpecs(
  meta: Pick<Meta, "layers">,
  base: string = window.location.origin,
): Record<string, SourceSpecification> {
  const geojson = (url: string, attribution: string): SourceSpecification => ({
    type: "geojson",
    data: new URL(url, base).href,
    attribution,
  });
  const { layers } = meta;
  const { heritageAttribution } = messages.map;
  return {
    [LAYER_IDS.gridSource]: {
      type: "vector",
      url: pmtilesUrl(layers.grid.url, base),
      // 여러 출처를 한 문장으로 적으면 참고 레이어의 같은 표기가 중복되지 않는다.
      attribution: [heritageAttribution, ATTRIBUTION.osm, ATTRIBUTION.dem, ATTRIBUTION.landcover].join(" | "),
    },
    [LAYER_IDS.excludedSource]: geojson(layers.excluded.url, ATTRIBUTION.landcover),
    [LAYER_IDS.waterwaysSource]: geojson(layers.waterways.url, ATTRIBUTION.osm),
    [LAYER_IDS.heritageSource]: geojson(layers.heritage.url, heritageAttribution),
    [LAYER_IDS.heritagePointsSource]: geojson(layers.heritage_points.url, heritageAttribution),
    [LAYER_IDS.boundarySource]: geojson(layers.boundary.url, ATTRIBUTION.osm),
  };
}

/** 배경지도가 글꼴 서버를 쓰면 그 지명의 글꼴을, 아니면 화면 글꼴을 쓴다(MapLibre가 직접 그린다). */
export function labelFonts(style: Pick<StyleSpecification, "glyphs" | "layers">): string[] {
  if (!style.glyphs) return ["IBM Plex Sans KR"];
  const stacks = style.layers.flatMap((layer) => {
    if (layer.type !== "symbol") return [];
    const font: unknown = layer.layout?.["text-font"];
    return Array.isArray(font) && font.every((name) => typeof name === "string") ? [font as string[]] : [];
  });
  return stacks.find((stack) => stack.some((name) => name.includes("Regular"))) ?? stacks[0] ?? ["Noto Sans Regular"];
}

const visibleWhen = (visible: boolean): "visible" | "none" => (visible ? "visible" : "none");

const zoneFilter = (zone: ZoneKind): ["==", ["get", "zone"], ZoneKind] => ["==", ["get", "zone"], zone];

function analysisLayers(state: LayerState): LayerSpecification[] {
  const spec = viewSpecOf(state.view);
  const shown = visibleWhen(spec !== null);
  if (!state.meta) return [];
  const metric = metricOf(state.meta, spec?.metric ?? "risk");
  const uncertainty = metricOf(state.meta, "uncertainty");

  const color = state.scale === "continuous" ? continuousColorExpression : classColorExpression;
  const lightFrom = uncertainty.classes.find((item) => item.level === 4)?.min ?? Number.MAX_SAFE_INTEGER;
  return [
    {
      id: LAYER_IDS.grid,
      type: "fill",
      source: LAYER_IDS.gridSource,
      "source-layer": "grid",
      layout: { visibility: shown },
      paint: {
        "fill-color": color(spec?.property ?? "risk", metric.classes, PALETTES[metric.key]),
        "fill-opacity": state.opacity,
        "fill-antialias": false,
      },
    },
    {
      id: LAYER_IDS.dots,
      type: "fill",
      source: LAYER_IDS.gridSource,
      "source-layer": "grid",
      filter: ["has", "uncertainty"],
      layout: { visibility: visibleWhen(spec?.dotted === true) },
      paint: {
        "fill-pattern": ["step", ["get", "uncertainty"], PATTERN_IDS.dotsDark, lightFrom, PATTERN_IDS.dotsLight],
        // 색각 이상에서도 신뢰도와 구별되도록 점은 정한 색 그대로 둔다. 색을 감추면(0%) 함께 감춘다.
        "fill-opacity": state.opacity > 0 ? 1 : 0,
      },
    },
    {
      id: LAYER_IDS.excluded,
      type: "fill",
      source: LAYER_IDS.excludedSource,
      layout: { visibility: shown },
      paint: { "fill-pattern": PATTERN_IDS.hatch },
    },
  ];
}

/** 유산 이름표의 글. 영어 화면에서는 받아 둔 영어 이름(유산 코드로 찾는다)을, 없으면 원래 이름을 쓴다. */
function heritageNameField(): ExpressionSpecification {
  const names = currentLanguage() === "en" ? useHeritageNamesStore.getState().names : null;
  return names
    ? ["coalesce", ["get", ["to-string", ["get", "code"]], ["literal", names]], ["get", "name"]]
    : ["get", "name"];
}

function referenceLayers(state: LayerState, fonts: string[]): LayerSpecification[] {
  if (!state.meta) return [];
  const { designated, protection, waterways, boundary } = state.references;
  const zones: ZoneKind[] = [];
  if (designated) zones.push("designated");
  if (protection) zones.push("protection");
  const pointFilter: ["in", ["get", "zone"], ["literal", ZoneKind[]]] = ["in", ["get", "zone"], ["literal", zones]];
  const casing = REFERENCE_COLORS.casing;
  return [
    {
      id: LAYER_IDS.waterways,
      type: "line",
      source: LAYER_IDS.waterwaysSource,
      layout: { visibility: visibleWhen(waterways), "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": REFERENCE_COLORS.waterway,
        "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.8, 14, 2.5],
      },
    },
    {
      id: LAYER_IDS.protectionCasing,
      type: "line",
      source: LAYER_IDS.heritageSource,
      filter: zoneFilter("protection"),
      layout: { visibility: visibleWhen(protection) },
      paint: { "line-color": casing, "line-width": 2.5, "line-opacity": 0.85 },
    },
    {
      id: LAYER_IDS.protection,
      type: "line",
      source: LAYER_IDS.heritageSource,
      filter: zoneFilter("protection"),
      layout: { visibility: visibleWhen(protection) },
      paint: { "line-color": REFERENCE_COLORS.outline, "line-width": 1.2, "line-dasharray": [3, 2] },
    },
    // 구역 안쪽은 칠하지 않는다. 옅은 채움도 등급 색을 옮겨 범례와 다르게 보인다.
    {
      id: LAYER_IDS.designatedCasing,
      type: "line",
      source: LAYER_IDS.heritageSource,
      filter: zoneFilter("designated"),
      layout: { visibility: visibleWhen(designated), "line-join": "round" },
      paint: { "line-color": casing, "line-width": 3.5, "line-opacity": 0.9 },
    },
    {
      id: LAYER_IDS.designated,
      type: "line",
      source: LAYER_IDS.heritageSource,
      filter: zoneFilter("designated"),
      layout: { visibility: visibleWhen(designated), "line-join": "round" },
      paint: { "line-color": REFERENCE_COLORS.outline, "line-width": 1.5 },
    },
    {
      id: LAYER_IDS.heritagePoints,
      type: "circle",
      source: LAYER_IDS.heritagePointsSource,
      maxzoom: 13,
      filter: pointFilter,
      layout: { visibility: visibleWhen(zones.length > 0) },
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2, 12, 3.5],
        "circle-color": casing,
        "circle-stroke-color": REFERENCE_COLORS.outline,
        "circle-stroke-width": 1.25,
      },
    },
    {
      id: LAYER_IDS.heritageNames,
      type: "symbol",
      source: LAYER_IDS.heritagePointsSource,
      minzoom: 13,
      filter: pointFilter,
      layout: {
        visibility: visibleWhen(zones.length > 0),
        "text-field": heritageNameField(),
        "text-font": fonts,
        "text-size": 12,
        "text-max-width": 9,
        "text-padding": 4,
      },
      paint: { "text-color": REFERENCE_COLORS.outline, "text-halo-color": casing, "text-halo-width": 1.5 },
    },
    {
      id: LAYER_IDS.boundaryCasing,
      type: "line",
      source: LAYER_IDS.boundarySource,
      layout: { visibility: visibleWhen(boundary), "line-join": "round" },
      paint: { "line-color": casing, "line-width": 4, "line-opacity": 0.9 },
    },
    {
      id: LAYER_IDS.boundary,
      type: "line",
      source: LAYER_IDS.boundarySource,
      layout: { visibility: visibleWhen(boundary), "line-join": "round" },
      paint: { "line-color": REFERENCE_COLORS.boundary, "line-width": 2, "line-dasharray": [4, 2] },
    },
  ];
}

const selectionLayers: readonly LayerSpecification[] = [
  {
    id: LAYER_IDS.selectionCasing,
    type: "line",
    source: LAYER_IDS.selectionSource,
    layout: { "line-join": "round" },
    paint: { "line-color": REFERENCE_COLORS.casing, "line-width": 5 },
  },
  {
    id: LAYER_IDS.selection,
    type: "line",
    source: LAYER_IDS.selectionSource,
    layout: { "line-join": "round" },
    paint: { "line-color": REFERENCE_COLORS.selection, "line-width": 2.5 },
  },
];

/** 아래에서 위 순서 */
export function layerSpecs(state: LayerState, fonts: string[]): LayerSpecification[] {
  return [...analysisLayers(state), ...referenceLayers(state, fonts), ...selectionLayers];
}

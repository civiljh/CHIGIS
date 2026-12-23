import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import type { LayerSpecification, StyleSpecification } from "maplibre-gl";
import { describe, expect, it } from "vitest";
import type { AnalysisViewKind } from "@/lib/analysis-view";
import { classColorExpression, continuousColorExpression } from "@/lib/map/expressions";
import { LAYER_IDS, labelFonts, layerSpecs, sourceSpecs, type LayerState } from "@/lib/map/layer-specs";
import { metricOf, PALETTES } from "@/lib/metrics";
import { makeMeta } from "@/test-utils/api-fixtures";
import { layerState } from "@/test-utils/layer-fixtures";

const ORIGIN = "http://localhost:3000";
const VIEWS: readonly AnalysisViewKind[] = ["risk", "type", "environment", "confidence", "uncertainty", "none"];

const byId = (layers: readonly LayerSpecification[], id: string): LayerSpecification => {
  const found = layers.find((layer) => layer.id === id);
  if (!found) throw new Error(`${id} 레이어가 없다`);
  return found;
};
const visibility = (state: LayerState, id: string): unknown =>
  (byId(layerSpecs(state, ["IBM Plex Sans KR"]), id).layout as { visibility?: string } | undefined)?.visibility;
const paint = (state: LayerState, id: string, key: string): unknown =>
  (byId(layerSpecs(state, ["IBM Plex Sans KR"]), id).paint as Record<string, unknown>)[key];

describe("sourceSpecs", () => {
  const sources = sourceSpecs(makeMeta(), ORIGIN);

  it("분석 정보가 준 주소를 그대로 쓴다. 격자는 pmtiles로 읽는다", () => {
    expect(sources[LAYER_IDS.gridSource]).toMatchObject({
      type: "vector",
      url: `pmtiles://${ORIGIN}/tiles/grid.pmtiles?v=000000000000`,
    });
    expect(sources[LAYER_IDS.boundarySource]).toMatchObject({
      type: "geojson",
      data: `${ORIGIN}/tiles/boundary.geojson?v=000000000000`,
    });
  });

  it("지도 출처 표기에 네 곳을 넣는다", () => {
    const grid = sources[LAYER_IDS.gridSource] as { attribution?: string };
    for (const name of ["국가유산청", "© OpenStreetMap contributors", "Copernicus DEM", "© ESA WorldCover 2021"]) {
      expect(grid.attribution).toContain(name);
    }
  });
});

describe("layerSpecs", () => {
  it.each(VIEWS.flatMap((kind) => (["classes", "continuous"] as const).map((scale) => [kind, scale] as const)))(
    "%s·%s에서 MapLibre 스타일 규격에 맞는다",
    (kind, scale) => {
      const state = layerState({ view: { kind, heritageType: "tomb" }, scale, meta: makeMeta() });
      const style: StyleSpecification = {
        version: 8,
        sources: {
          ...sourceSpecs(makeMeta(), ORIGIN),
          [LAYER_IDS.selectionSource]: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
        },
        layers: layerSpecs(state, ["IBM Plex Sans KR"]),
      };
      expect(validateStyleMin(style).map((error) => error.message)).toEqual([]);
    },
  );

  it("아래부터 격자, 점무늬, 빗금, 하천, 유산, 시 경계, 선택한 격자 순서다", () => {
    const ids = layerSpecs(layerState({ meta: makeMeta() }), []).map((layer) => layer.id);
    const order: string[] = [
      LAYER_IDS.grid,
      LAYER_IDS.dots,
      LAYER_IDS.excluded,
      LAYER_IDS.waterways,
      LAYER_IDS.designated,
      LAYER_IDS.heritagePoints,
      LAYER_IDS.heritageNames,
      LAYER_IDS.boundary,
      LAYER_IDS.selection,
    ];
    expect(ids.filter((id) => order.includes(id))).toEqual(order);
  });

  it("지정구역과 보호구역의 안쪽은 칠하지 않는다(안쪽의 등급 색이 달라지지 않게)", () => {
    const layers = layerSpecs(layerState({ meta: makeMeta() }), []);
    const heritage = layers.filter((layer) => "source" in layer && layer.source === LAYER_IDS.heritageSource);

    expect(heritage.length).toBeGreaterThan(0);
    expect(heritage.map((layer) => layer.type)).not.toContain("fill");
  });

  it("분석 정보를 받기 전에는 선택한 격자만 그린다", () => {
    expect(layerSpecs(layerState(), []).map((layer) => layer.id)).toEqual([
      LAYER_IDS.selectionCasing,
      LAYER_IDS.selection,
    ]);
  });

  it("지표마다 타일의 값과 그 지표의 경계·색으로 칠하고, 유형과 환경 유사도는 위험도의 것을 쓴다", () => {
    const meta = makeMeta();
    const risk = metricOf(meta, "risk").classes;
    const state = (kind: AnalysisViewKind, scale: "classes" | "continuous" = "classes"): LayerState =>
      layerState({ meta, scale, view: { kind, heritageType: "fortress" } });

    expect(paint(state("risk"), LAYER_IDS.grid, "fill-color")).toEqual(
      classColorExpression("risk", risk, PALETTES.risk),
    );
    expect(paint(state("type"), LAYER_IDS.grid, "fill-color")).toEqual(
      classColorExpression("fortress", risk, PALETTES.risk),
    );
    expect(paint(state("environment", "continuous"), LAYER_IDS.grid, "fill-color")).toEqual(
      continuousColorExpression("environment", risk, PALETTES.risk),
    );
    expect(paint(state("confidence"), LAYER_IDS.grid, "fill-color")).toEqual(
      classColorExpression("confidence", metricOf(meta, "confidence").classes, PALETTES.confidence),
    );
  });

  it("격자 사이에 선이 보이지 않게 하고, 불투명도를 따른다", () => {
    const state = layerState({ meta: makeMeta(), opacity: 0.4 });
    expect(paint(state, LAYER_IDS.grid, "fill-antialias")).toBe(false);
    expect(paint(state, LAYER_IDS.grid, "fill-opacity")).toBe(0.4);
  });

  it("점무늬는 불확실성에서만 보이고, 4등급부터 밝은 점이다", () => {
    const meta = makeMeta();
    for (const scale of ["classes", "continuous"] as const) {
      const state = layerState({ meta, scale, view: { kind: "uncertainty", heritageType: "tomb" } });
      expect(visibility(state, LAYER_IDS.dots)).toBe("visible");
      expect(paint(state, LAYER_IDS.dots, "fill-pattern")).toEqual([
        "step",
        ["get", "uncertainty"],
        "chigis-dots-dark",
        metricOf(meta, "uncertainty").classes[3]!.min,
        "chigis-dots-light",
      ]);
    }
    expect(visibility(layerState({ meta }), LAYER_IDS.dots)).toBe("none");
  });

  it("점무늬는 격자가 보이는 모든 축척에서, 정한 색 그대로 보인다(불투명도 0이면 함께 숨는다)", () => {
    const meta = makeMeta();
    const view = { kind: "uncertainty", heritageType: "tomb" } as const;
    for (const opacity of [0.1, 0.72, 1]) {
      expect(paint(layerState({ meta, view, opacity }), LAYER_IDS.dots, "fill-opacity")).toBe(1);
    }
    expect(paint(layerState({ meta, view, opacity: 0 }), LAYER_IDS.dots, "fill-opacity")).toBe(0);
    const dots = layerSpecs(layerState({ meta, view }), []).find((layer) => layer.id === LAYER_IDS.dots);
    expect(dots).not.toHaveProperty("minzoom");
    expect(dots).not.toHaveProperty("maxzoom");
  });

  it("표시 안 함이면 격자·점무늬·수면 빗금을 숨기고, 참고 레이어는 남긴다", () => {
    const state = layerState({ meta: makeMeta(), view: { kind: "none", heritageType: "tomb" } });
    for (const id of [LAYER_IDS.grid, LAYER_IDS.dots, LAYER_IDS.excluded]) {
      expect(visibility(state, id)).toBe("none");
    }
    expect(visibility(state, LAYER_IDS.waterways)).toBe("visible");
    expect(visibility(state, LAYER_IDS.boundary)).toBe("visible");
  });

  it("참고 레이어의 체크를 따른다. 유산 점과 이름은 고른 구역만 보인다", () => {
    const state = layerState({
      meta: makeMeta(),
      references: { designated: false, protection: true, waterways: false, boundary: false },
    });
    expect(visibility(state, LAYER_IDS.designated)).toBe("none");
    expect(visibility(state, LAYER_IDS.protection)).toBe("visible");
    expect(visibility(state, LAYER_IDS.waterways)).toBe("none");
    expect(visibility(state, LAYER_IDS.boundary)).toBe("none");
    const points = byId(layerSpecs(state, []), LAYER_IDS.heritagePoints);
    expect("filter" in points && points.filter).toEqual(["in", ["get", "zone"], ["literal", ["protection"]]]);
    expect(visibility(state, LAYER_IDS.heritagePoints)).toBe("visible");
  });

  it("지정·보호구역을 모두 끄면 유산 점과 이름도 숨긴다", () => {
    const state = layerState({
      meta: makeMeta(),
      references: { designated: false, protection: false, waterways: true, boundary: true },
    });
    expect(visibility(state, LAYER_IDS.heritagePoints)).toBe("none");
    expect(visibility(state, LAYER_IDS.heritageNames)).toBe("none");
  });

  it("유산은 줌 13 미만에서 점, 13 이상에서 이름을 보인다", () => {
    const layers = layerSpecs(layerState({ meta: makeMeta() }), ["x"]);
    expect(byId(layers, LAYER_IDS.heritagePoints)).toMatchObject({ maxzoom: 13 });
    expect(byId(layers, LAYER_IDS.heritageNames)).toMatchObject({
      minzoom: 13,
      layout: { "text-font": ["x"] },
    });
  });
});

describe("labelFonts", () => {
  it("배경지도에 글꼴 주소가 있으면 배경지도 지명의 글꼴을 쓴다", () => {
    const style: StyleSpecification = {
      version: 8,
      glyphs: "https://example.test/{fontstack}/{range}.pbf",
      sources: {},
      layers: [
        { id: "a", type: "symbol", source: "s", layout: { "text-font": ["Noto Sans Italic"] } },
        { id: "b", type: "symbol", source: "s", layout: { "text-font": ["Noto Sans Regular"] } },
      ],
    };
    expect(labelFonts(style)).toEqual(["Noto Sans Regular"]);
  });

  it("글꼴 주소가 없으면(배경 없음) 화면 글꼴로 직접 그린다", () => {
    expect(labelFonts({ layers: [] })).toEqual(["IBM Plex Sans KR"]);
  });
});

import type { Map as MapLibreMap } from "maplibre-gl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AnalysisLayers, type AnalysisLayersCallbacks } from "@/lib/map/analysis-layers";
import { createBlankStyle } from "@/lib/map/basemap-style";
import { classColorExpression } from "@/lib/map/expressions";
import { LAYER_IDS, LAYER_LIST, PATTERN_IDS, layerSpecs, type LayerState } from "@/lib/map/layer-specs";
import { PATTERN_PIXEL_RATIO } from "@/lib/map/patterns";
import { metricOf, PALETTES } from "@/lib/metrics";
import { makeCell, makeMeta } from "@/test-utils/api-fixtures";
import { FakeMap } from "@/test-utils/fake-maplibre";
import { layerState } from "@/test-utils/layer-fixtures";

const asMap = (map: FakeMap): MapLibreMap => map as unknown as MapLibreMap;
const idsOf = (map: FakeMap): string[] => map.layers.map((layer) => layer.id);
const ownIds = (map: FakeMap): string[] => idsOf(map).filter((id) => id.startsWith("chigis-"));

/** 배경지도 위에 자리 표시 레이어(`anchor`)를 넣은 지도. 제어기가 style.load마다 하는 일이다. */
function standardMap(): FakeMap {
  const map = new FakeMap({
    style: {
      version: 8,
      glyphs: "https://fonts.example.test/{fontstack}/{range}.pbf",
      sources: { openmaptiles: { type: "vector" } },
      layers: [
        { id: "background", type: "background" },
        { id: "road", type: "line", source: "openmaptiles" },
        { id: "place", type: "symbol", source: "openmaptiles", layout: { "text-font": ["Noto Sans Regular"] } },
      ],
    },
  });
  map.addLayer({ id: "anchor", type: "background", layout: { visibility: "none" } }, "place");
  return map;
}

function callbacks(): { [K in keyof AnalysisLayersCallbacks]: ReturnType<typeof vi.fn<AnalysisLayersCallbacks[K]>> } {
  return {
    onHover: vi.fn<AnalysisLayersCallbacks["onHover"]>(),
    onTileError: vi.fn<AnalysisLayersCallbacks["onTileError"]>(),
    onPatternError: vi.fn<AnalysisLayersCallbacks["onPatternError"]>(),
  };
}

function setup(state: LayerState = layerState({ meta: makeMeta() })) {
  const map = standardMap();
  const events = callbacks();
  const layers = new AnalysisLayers(state, events);
  layers.attach(asMap(map), "anchor");
  return { map, events, layers };
}

const selectionData = (map: FakeMap): { features: { geometry: unknown }[] } =>
  map.getSource(LAYER_IDS.selectionSource)!.data as { features: { geometry: unknown }[] };

describe("레이어 넣기", () => {
  it("분석 정보를 받기 전에는 선택 테두리만 넣고, 받으면 그 아래에 격자와 참고 레이어를 순서대로 넣는다", () => {
    const { map, layers } = setup(layerState());
    expect(idsOf(map)).toEqual(["background", "road", LAYER_IDS.selectionCasing, LAYER_IDS.selection, "anchor", "place"]);

    const ready = layerState({ meta: makeMeta() });
    layers.setState(ready);

    const expected = layerSpecs(ready, []).map((layer) => layer.id);
    expect(idsOf(map)).toEqual(["background", "road", ...expected, "anchor", "place"]);
    expect(map.getSource(LAYER_IDS.gridSource)?.spec).toMatchObject({ type: "vector" });
  });

  it("레이어 목록이 넣는 레이어와 같다(지울 때 빠뜨리지 않는다)", () => {
    const { map } = setup();
    expect([...ownIds(map)].sort()).toEqual([...LAYER_LIST].sort());
  });

  it("유산 이름은 배경지도 지명의 글꼴로 적는다", () => {
    const { map } = setup();
    expect(map.getLayer(LAYER_IDS.heritageNames)?.layout?.["text-font"]).toEqual(["Noto Sans Regular"]);
  });

  it("점무늬와 빗금 그림을 화면 두 배 해상도로 넣는다", () => {
    const { map, events } = setup();
    for (const id of Object.values(PATTERN_IDS)) {
      expect(map.images.get(id)).toMatchObject({ options: { pixelRatio: PATTERN_PIXEL_RATIO } });
    }
    expect(events.onPatternError).toHaveBeenLastCalledWith(false);
  });

  it.each([
    ["넣지 못하면", (map: FakeMap) => void vi.spyOn(map, "addImage").mockImplementation(() => map)],
    [
      "넣다가 오류가 나면",
      (map: FakeMap) =>
        void vi.spyOn(map, "addImage").mockImplementation(() => {
          throw new Error("잘못된 그림");
        }),
    ],
  ])("무늬를 %s 알리고, 레이어는 그대로 넣는다", (_name, breakImages) => {
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const map = standardMap();
    breakImages(map);
    const events = callbacks();
    const layers = new AnalysisLayers(layerState({ meta: makeMeta() }), events);

    layers.attach(asMap(map), "anchor");

    expect(events.onPatternError).toHaveBeenLastCalledWith(true);
    expect(map.getLayer(LAYER_IDS.grid)).toBeDefined();
    expect(map.getLayer(LAYER_IDS.boundary)).toBeDefined();
    expect(log).toHaveBeenCalled();
  });
});

describe("상태 바꾸기", () => {
  it("지표를 바꾸면 소스를 다시 만들지 않고 색과 보이기만 바꾼다", () => {
    const meta = makeMeta();
    const { map, layers } = setup(layerState({ meta }));
    const source = map.getSource(LAYER_IDS.gridSource);

    layers.setState(layerState({ meta, view: { kind: "uncertainty", heritageType: "tomb" }, opacity: 0.5 }));

    expect(map.getSource(LAYER_IDS.gridSource)).toBe(source);
    const grid = map.getLayer(LAYER_IDS.grid)!;
    expect(grid.paint?.["fill-color"]).toEqual(
      classColorExpression("uncertainty", metricOf(meta, "uncertainty").classes, PALETTES.uncertainty),
    );
    expect(grid.paint?.["fill-opacity"]).toBe(0.5);
    expect(map.getLayer(LAYER_IDS.dots)?.layout?.["visibility"]).toBe("visible");
  });

  it("참고 레이어의 체크와 구역 거름을 바꾼다", () => {
    const meta = makeMeta();
    const { map, layers } = setup(layerState({ meta }));
    layers.setState(
      layerState({ meta, references: { designated: false, protection: true, waterways: false, boundary: true } }),
    );
    expect(map.getLayer(LAYER_IDS.designated)?.layout?.["visibility"]).toBe("none");
    expect(map.getLayer(LAYER_IDS.protection)?.layout?.["visibility"]).toBe("visible");
    expect(map.getLayer(LAYER_IDS.waterways)?.layout?.["visibility"]).toBe("none");
    expect(map.getLayer(LAYER_IDS.heritagePoints)?.filter).toEqual(["in", ["get", "zone"], ["literal", ["protection"]]]);
  });

  it("선택한 격자의 테두리를 그리고 풀면 지운다. 같은 선택은 다시 보내지 않는다", () => {
    const meta = makeMeta();
    const { polygon } = makeCell();
    const { map, layers } = setup(layerState({ meta }));
    const source = map.getSource(LAYER_IDS.selectionSource)!;

    const selected = layerState({ meta, selection: polygon });
    layers.setState(selected);
    layers.setState({ ...selected, opacity: 0.3 });

    expect(source.setData).toHaveBeenCalledOnce();
    expect(selectionData(map).features).toEqual([{ type: "Feature", properties: {}, geometry: polygon }]);

    layers.setState(layerState({ meta }));
    expect(selectionData(map).features).toEqual([]);
  });
});

describe("배경지도 전환과 등록 해제", () => {
  it("스타일이 바뀌는 동안에는 지도를 건드리지 않고, 다시 붙으면 설정과 선택을 되살린다", () => {
    const meta = makeMeta();
    const { polygon } = makeCell();
    const { map, layers } = setup(layerState({ meta }));

    layers.release();
    map.setStyle(createBlankStyle());
    const changed = layerState({ meta, view: { kind: "confidence", heritageType: "tomb" }, selection: polygon });
    layers.setState(changed);
    expect(ownIds(map)).toEqual([]);

    map.addLayer({ id: "anchor", type: "background" });
    layers.attach(asMap(map), "anchor");

    expect(idsOf(map)).toEqual(["background", ...layerSpecs(changed, []).map((layer) => layer.id), "anchor"]);
    expect(selectionData(map).features).toHaveLength(1);
    expect(map.getLayer(LAYER_IDS.heritageNames)?.layout?.["text-font"]).toEqual(["IBM Plex Sans KR"]);
    expect(map.images.size).toBe(Object.keys(PATTERN_IDS).length);
  });

  it("등록을 풀면 넣은 것을 모두 지우고 지도 이벤트도 듣지 않는다", () => {
    const { map, layers, events } = setup();
    layers.detach(asMap(map));
    expect(ownIds(map)).toEqual([]);
    expect([...map.sources.keys()]).toEqual(["openmaptiles"]);
    expect(map.images.size).toBe(0);
    for (const type of ["mousemove", "mouseout", "move", "idle", "error"]) expect(map.listenerCount(type)).toBe(0);
    expect(events.onHover).not.toHaveBeenCalled();
  });

  it("바뀐 스타일에 레이어가 없어도 지울 때 오류가 없다", () => {
    const { map, layers } = setup();
    layers.release();
    map.setStyle(createBlankStyle());
    expect(() => layers.detach(asMap(map))).not.toThrow();
  });
});

describe("마우스 아래의 값", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame"] });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  const cell = { e: 11552, n: 17611, risk: 87, confidence: 61 };

  it("한 화면 갱신에 한 번만 읽어 격자 ID와 지금 지표의 값을 알린다", () => {
    const { map, events } = setup();
    map.renderedFeatures = [{ properties: cell }];

    map.emit("mousemove", { point: { x: 1, y: 2 } });
    map.emit("mousemove", { point: { x: 3, y: 4 } });
    expect(events.onHover).not.toHaveBeenCalled();
    vi.advanceTimersToNextFrame();

    expect(map.queryRenderedFeatures).toHaveBeenCalledExactlyOnceWith([3, 4], { layers: [LAYER_IDS.grid] });
    expect(events.onHover).toHaveBeenCalledExactlyOnceWith({ cellId: "100m_E1155200_N1761100", value: 87 });

    map.emit("mousemove", { point: { x: 3, y: 5 } });
    vi.advanceTimersToNextFrame();
    expect(events.onHover).toHaveBeenCalledOnce();
  });

  it("지표를 바꾸면 마우스를 움직이지 않아도 새 값을 알린다", () => {
    const meta = makeMeta();
    const { map, layers, events } = setup(layerState({ meta }));
    map.renderedFeatures = [{ properties: cell }];
    map.emit("mousemove", { point: { x: 1, y: 1 } });
    vi.advanceTimersToNextFrame();

    layers.setState(layerState({ meta, view: { kind: "confidence", heritageType: "tomb" } }));
    vi.advanceTimersToNextFrame();

    expect(events.onHover).toHaveBeenLastCalledWith({ cellId: "100m_E1155200_N1761100", value: 61 });
  });

  it("격자가 없는 곳이나 지도 밖에서는 지운다", () => {
    const { map, events } = setup();
    map.renderedFeatures = [{ properties: cell }];
    map.emit("mousemove", { point: { x: 1, y: 1 } });
    vi.advanceTimersToNextFrame();

    map.renderedFeatures = [];
    map.emit("mousemove", { point: { x: 9, y: 9 } });
    vi.advanceTimersToNextFrame();
    expect(events.onHover).toHaveBeenLastCalledWith(null);

    map.emit("mouseout");
    expect(events.onHover).toHaveBeenCalledTimes(2);
  });

  it("지도가 움직이면 같은 화면 자리를 다시 읽고, 그 자리가 지도 밖이 되면 지운다", () => {
    const { map, events } = setup();
    map.renderedFeatures = [{ properties: cell }];
    map.emit("mousemove", { point: { x: 500, y: 200 } });
    vi.advanceTimersToNextFrame();

    map.setCanvasBox(264, 0, 536, 600);
    map.emit("move");
    vi.advanceTimersToNextFrame();
    expect(map.queryRenderedFeatures).toHaveBeenLastCalledWith([236, 200], { layers: [LAYER_IDS.grid] });

    map.setCanvasBox(0, 0, 400, 600);
    map.emit("move");
    vi.advanceTimersToNextFrame();
    expect(events.onHover).toHaveBeenLastCalledWith(null);

    map.setCanvasBox(0, 0, 800, 600);
    map.emit("move");
    vi.advanceTimersToNextFrame();
    expect(events.onHover).toHaveBeenLastCalledWith(null);
  });

  it("마우스가 멈춰 있는 동안 타일이 도착하면 값을 읽는다", () => {
    const { map, events } = setup();
    map.emit("mousemove", { point: { x: 3, y: 4 } });
    vi.advanceTimersToNextFrame();
    expect(events.onHover).not.toHaveBeenCalled();

    map.renderedFeatures = [{ properties: cell }];
    map.emit("idle");
    vi.advanceTimersToNextFrame();
    expect(events.onHover).toHaveBeenLastCalledWith({ cellId: "100m_E1155200_N1761100", value: 87 });
  });

  it("스타일이 바뀌면 보이던 값을 지운다", () => {
    const { map, layers, events } = setup();
    map.renderedFeatures = [{ properties: cell }];
    map.emit("mousemove", { point: { x: 1, y: 1 } });
    vi.advanceTimersToNextFrame();

    layers.release();

    expect(events.onHover).toHaveBeenLastCalledWith(null);
  });

  it("표시 안 함이면 읽지 않는다", () => {
    const { map, events } = setup(layerState({ meta: makeMeta(), view: { kind: "none", heritageType: "tomb" } }));
    map.renderedFeatures = [{ properties: cell }];
    map.emit("mousemove", { point: { x: 1, y: 1 } });
    vi.advanceTimersToNextFrame();
    expect(map.queryRenderedFeatures).not.toHaveBeenCalled();
    expect(events.onHover).not.toHaveBeenCalled();
  });
});

describe("타일 오류", () => {
  it("이 화면의 지도 파일 오류만 알린다. 다시 붙으면 처음 상태로 돌린다", () => {
    const { map, layers, events } = setup();
    expect(events.onTileError).toHaveBeenLastCalledWith(false);

    map.emit("error", { sourceId: "openmaptiles", error: new Error("배경지도") });
    map.emit("error", { error: new Error("글꼴") });
    expect(events.onTileError).not.toHaveBeenCalledWith(true);

    map.emit("error", { sourceId: LAYER_IDS.gridSource, error: new Error("타일") });
    expect(events.onTileError).toHaveBeenLastCalledWith(true);

    layers.release();
    map.setStyle(createBlankStyle());
    layers.attach(asMap(map), undefined);
    expect(events.onTileError).toHaveBeenLastCalledWith(false);
  });
});

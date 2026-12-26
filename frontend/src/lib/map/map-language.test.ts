/** 언어를 바꿀 때의 지도: 지도를 다시 만들지 않고 지명, 버튼 이름, 유산 이름표, 출처 표기만 고친다. */
import type { Map as MapLibreMap } from "maplibre-gl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setLanguage } from "@/lib/i18n/language";
import { AnalysisLayers } from "@/lib/map/analysis-layers";
import { placeNameExpression, type StyleJson } from "@/lib/map/basemap-style";
import { MapController, type MapControllerOptions } from "@/lib/map/controller";
import { resetHeritageNames } from "@/lib/map/heritage-names";
import { LAYER_IDS } from "@/lib/map/layer-specs";
import { OverlayRegistry } from "@/lib/map/overlays";
import { messagesEn } from "@/lib/messages.en";
import { messagesKo } from "@/lib/messages.ko";
import { makeMeta } from "@/test-utils/api-fixtures";
import { FakeMap, fakeMapLibre } from "@/test-utils/fake-maplibre";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import { layerState } from "@/test-utils/layer-fixtures";

const NAMES = "/api/v1/heritage-names";
const CODE = "00000000000000001";
const namesResponse = () => jsonResponse({ names: { [CODE]: "Test tomb" }, note: "Unofficial English titles." });

function standardStyle(): StyleJson {
  return {
    version: 8,
    glyphs: "https://fonts.example.test/{fontstack}/{range}.pbf",
    sources: { openmaptiles: { type: "vector", url: "https://tiles.example.test/planet" } },
    layers: [
      { id: "background", type: "background" },
      {
        id: "label_city",
        type: "symbol",
        source: "openmaptiles",
        layout: { "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"]] },
      },
      { id: "road_ref", type: "symbol", source: "openmaptiles", layout: { "text-field": ["get", "ref"] } },
    ],
  };
}

function createController(loadStyle: NonNullable<MapControllerOptions["loadStyle"]> = async () => standardStyle()) {
  const container = document.createElement("div");
  // 가짜 지도 버튼은 그림만 있으므로 MapLibre가 만드는 버튼을 손으로 둔다.
  for (const name of ["zoom-in", "zoom-out"]) {
    const button = document.createElement("button");
    button.className = `maplibregl-ctrl-${name}`;
    container.append(button);
  }
  document.body.append(container);
  const controller = new MapController({
    container,
    maplibre: fakeMapLibre,
    styleUrl: "https://styles.example.test/positron",
    initialBasemap: "standard",
    callbacks: {
      onPhase: vi.fn(),
      onRetrying: vi.fn(),
      onRetryResult: vi.fn(),
      onPointer: vi.fn(),
      onViewport: vi.fn(),
      onClick: vi.fn(),
      onFatal: vi.fn(),
    },
    loadStyle,
    warmUpFont: async () => true,
    prefersReducedMotion: () => false,
    overlays: new OverlayRegistry(),
  });
  return { controller, container };
}

function settle(map: FakeMap = FakeMap.last): void {
  map.emit("style.load");
  map.emit("idle");
}

const textField = (map: FakeMap, id: string): unknown => map.getLayer(id)?.layout?.["text-field"];

function switchTo(language: "ko" | "en", controller: MapController): void {
  setLanguage(language);
  controller.updateLanguage();
}

/** 시험에서 붙인 레이어. 언어 구독이 다음 시험에 남지 않게 뗀다. */
const attached: AnalysisLayers[] = [];

beforeEach(() => {
  FakeMap.reset();
  resetHeritageNames();
});

afterEach(() => {
  for (const layers of attached.splice(0)) layers.release();
  resetHeritageNames();
  vi.unstubAllGlobals();
  document.body.replaceChildren();
});

describe("지명과 버튼 이름", () => {
  it("언어를 바꾸면 지명, 지도 버튼과 지도의 이름만 고친다. 도로 번호와 이 화면의 레이어는 두고 지도는 그대로다", async () => {
    const { controller, container } = createController();
    await controller.start();
    settle();
    const map = FakeMap.last;
    map.addLayer({ id: "chigis-own", type: "symbol", layout: { "text-field": ["get", "name"] } });

    switchTo("en", controller);

    expect(textField(map, "label_city")).toEqual(placeNameExpression("en"));
    expect(textField(map, "road_ref")).toEqual(["get", "ref"]);
    expect(textField(map, "chigis-own")).toEqual(["get", "name"]);
    expect(container.querySelector(".maplibregl-ctrl-zoom-in")).toHaveAccessibleName(messagesEn.map.zoomIn);
    expect(container.querySelector(".maplibregl-ctrl-zoom-out")).toHaveAttribute("title", messagesEn.map.zoomOut);
    expect(map.canvas).toHaveAttribute("aria-label", messagesEn.map.label);
    expect(FakeMap.instances).toHaveLength(1);
    expect(map.styleCalls).toHaveLength(0);

    switchTo("ko", controller);

    expect(textField(map, "label_city")).toEqual(placeNameExpression("ko"));
    expect(container.querySelector(".maplibregl-ctrl-zoom-in")).toHaveAccessibleName(messagesKo.map.zoomIn);
  });

  it("배경지도를 끈 사이에 언어를 바꾸고 다시 켜도 지명은 새 언어다", async () => {
    const { controller } = createController();
    await controller.start();
    settle();
    controller.setBasemap("none");
    settle();

    switchTo("en", controller);
    controller.setBasemap("standard");
    await vi.waitFor(() => expect(FakeMap.last.getLayer("label_city")).toBeDefined());
    settle();

    expect(textField(FakeMap.last, "label_city")).toEqual(placeNameExpression("en"));
  });

  it("스타일을 받는 사이에 언어를 바꿔도 지명은 새 언어다", async () => {
    let arrive: (style: StyleJson) => void = () => undefined;
    const { controller } = createController(() => new Promise<StyleJson>((resolve) => (arrive = resolve)));
    const started = controller.start();
    switchTo("en", controller);
    arrive(standardStyle());
    await started;
    settle();

    expect(textField(FakeMap.last, "label_city")).toEqual(placeNameExpression("en"));
  });
});

/** 배경지도 위에 자리 표시 레이어를 둔 지도. 제어기가 style.load마다 하는 일이다. */
function analysisMap() {
  const map = new FakeMap({ style: standardStyle() });
  map.addLayer({ id: "anchor", type: "background" }, "label_city");
  const layers = new AnalysisLayers(layerState({ meta: makeMeta() }), {
    onHover: () => undefined,
    onTileError: () => undefined,
    onPatternError: () => undefined,
  });
  layers.attach(map as unknown as MapLibreMap, "anchor");
  attached.push(layers);
  return { map, layers };
}

const heritageField = (map: FakeMap) => JSON.stringify(textField(map, LAYER_IDS.heritageNames));
const attributionOf = (map: FakeMap): unknown =>
  (map.getSource(LAYER_IDS.heritageSource) as unknown as { attribution?: string }).attribution;

describe("유산 이름표와 출처 표기", () => {
  it("영어로 바꾸면 영어 이름을 받는 대로 이름표를 고치고, 한국어로 돌리면 원래 이름이다", async () => {
    const fetchMock = stubFetch({ [NAMES]: namesResponse });
    const { map } = analysisMap();
    expect(heritageField(map)).toBe(JSON.stringify(["get", "name"]));
    expect(fetchMock).not.toHaveBeenCalled();

    setLanguage("en");
    await vi.waitFor(() => expect(heritageField(map)).toContain("Test tomb"));

    setLanguage("ko");
    expect(heritageField(map)).toBe(JSON.stringify(["get", "name"]));
    setLanguage("en");
    expect(heritageField(map)).toContain("Test tomb");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("영어 이름을 받지 못하면 원래 이름으로 둔다", async () => {
    const fetchMock = stubFetch({ [NAMES]: () => jsonResponse({ detail: "Error" }, { status: 500 }) });
    const { map } = analysisMap();

    setLanguage("en");
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(heritageField(map)).toBe(JSON.stringify(["get", "name"]));
  });

  it("언어를 바꾸면 넣어 둔 소스의 출처 표기만 고치고 지도에 알린다", () => {
    stubFetch({ [NAMES]: namesResponse });
    const { map } = analysisMap();
    const source = map.getSource(LAYER_IDS.heritageSource);
    const changed = vi.fn();
    map.on("styledata", changed);
    expect(changed).not.toHaveBeenCalled();

    setLanguage("en");

    expect(map.getSource(LAYER_IDS.heritageSource)).toBe(source);
    expect(attributionOf(map)).toBe(messagesEn.map.heritageAttribution);
    expect(changed).toHaveBeenCalled();
  });

  it("지도에서 뗀 뒤에는 언어를 바꿔도 아무것도 하지 않는다", () => {
    const fetchMock = stubFetch({ [NAMES]: namesResponse });
    const { map, layers } = analysisMap();
    const before = heritageField(map);
    layers.release();

    setLanguage("en");

    expect(heritageField(map)).toBe(before);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

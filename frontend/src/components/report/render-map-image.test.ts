import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setLanguage } from "@/lib/i18n/language";
import { createBlankStyle, type StyleJson } from "@/lib/map/basemap-style";
import { resetHeritageNames } from "@/lib/map/heritage-names";
import { LAYER_IDS } from "@/lib/map/layer-specs";
import { pictureBounds } from "@/lib/report/map-picture";
import { deferred, SQUARE } from "@/lib/zone/testing";
import { makeMeta } from "@/test-utils/api-fixtures";
import { FakeMap, addProtocol, setWorkerUrl } from "@/test-utils/fake-maplibre";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";
import {
  BASEMAP_WAIT_MS,
  MAP_TIMEOUT_MS,
  NAMES_WAIT_MS,
  renderMapImage,
  type MapImage,
  type MapImageDeps,
  type ReportMapLibre,
} from "./render-map-image";

const PNG = "data:image/png;base64,AAAA";
const ATTRIBUTION = "OpenFreeMap © OpenMapTiles | 국가유산청 | © OpenStreetMap contributors";
const ZONE_LINE = "chigis-report-zone-line";

/** 배경지도 소스가 하나 있는 스타일 */
const BASEMAP: StyleJson = {
  version: 8,
  sources: { openmaptiles: { type: "vector", url: "https://tiles.example/planet" } },
  layers: [
    { id: "background", type: "background" },
    { id: "road", type: "line", source: "openmaptiles" },
    { id: "place", type: "symbol", source: "openmaptiles" },
  ],
  glyphs: "https://tiles.example/{fontstack}/{range}.pbf",
};

/** 다음에 만드는 지도에 적용할 설정 */
let missingPatterns = false;
/** 레이어마다 화면에 그려진 것의 수 */
let rendered: Record<string, number> = {};

/** 지도 화면의 가짜 지도에 이 그림에 필요한 부분(출처 표기, 그림 내보내기, 거리 재기)을 더한다. */
class PictureMap extends FakeMap {
  /** 화면 x 좌표 1px이 1m */
  override readonly unproject = vi.fn(([x]: [number, number]) => ({
    lng: x,
    lat: 0,
    distanceTo: (other: { lng: number }) => Math.abs(other.lng - x),
  })) as unknown as FakeMap["unproject"];

  override readonly queryRenderedFeatures = vi.fn((query: unknown) => {
    const [layer] = (query as { layers: string[] }).layers;
    return Array.from({ length: rendered[layer!] ?? 0 }, () => ({ properties: {} }));
  }) as unknown as FakeMap["queryRenderedFeatures"];

  /** 실제 지도처럼 레이어를 `beforeId` 아래로 옮긴다. */
  moveLayer(id: string, beforeId?: string): this {
    const layer = this.getLayer(id)!;
    this.removeLayer(id);
    return this.addLayer(layer, beforeId);
  }

  constructor(options: Record<string, unknown>) {
    super(options);
    this.canvas.toDataURL = () => PNG;
    if (options["attributionControl"]) {
      const inner = document.createElement("div");
      inner.className = "maplibregl-ctrl-attrib-inner";
      inner.textContent = ` ${ATTRIBUTION} `;
      (options["container"] as HTMLElement).appendChild(inner);
    }
  }

  override addImage(id: string, image: unknown, options?: unknown): this {
    if (missingPatterns) return this;
    return super.addImage(id, image, options);
  }
}

const fakeLibrary = () =>
  ({ Map: PictureMap, addProtocol, setWorkerUrl }) as unknown as ReportMapLibre;

const request = () => ({
  meta: makeMeta(),
  geometry: SQUARE,
  bounds: [129.3, 35.9, 129.303, 35.902] as const,
  bufferM: 500,
});

const deps = (overrides: Partial<MapImageDeps> = {}): MapImageDeps => ({
  loadMaplibre: async () => fakeLibrary(),
  loadStyle: async () => structuredClone(BASEMAP),
  warmUpFont: async () => true,
  ...overrides,
});

const maps = () => FakeMap.instances as PictureMap[];

/** 기다리는 약속들을 진행시킨다. */
const settle = () => vi.advanceTimersByTimeAsync(0);

let controller: AbortController;

/** 그리기를 시작하고 지도가 만들어질 때까지 기다린다. */
async function start(overrides: Partial<MapImageDeps> = {}) {
  const promise = renderMapImage(request(), controller.signal, deps(overrides));
  let result: MapImage | undefined;
  void promise.then((value) => {
    result = value;
  });
  await settle();
  return { promise, current: () => result };
}

async function load(map: PictureMap) {
  map.emit("style.load");
  await settle();
}

async function idle(map: PictureMap) {
  map.emit("idle");
  await settle();
}

beforeEach(() => {
  vi.useFakeTimers();
  FakeMap.reset();
  setWorkerUrl.mockClear();
  addProtocol.mockClear();
  missingPatterns = false;
  rendered = { [LAYER_IDS.grid]: 1 };
  controller = new AbortController();
});

afterEach(() => {
  controller.abort();
  vi.useRealTimers();
  document.body.replaceChildren();
});

describe("보고서의 지도 그림", () => {
  it("보이지 않는 고정 크기 지도를 만들어 다 그려지면 PNG와 출처, 축척을 돌려주고 지도를 없앤다", async () => {
    const run = await start();
    const map = maps()[0]!;
    await load(map);
    expect(run.current()).toBeUndefined();

    await idle(map);

    expect(run.current()).toEqual({
      status: "ready",
      src: PNG,
      attribution: ATTRIBUTION,
      // 160px이 160m이므로 100m 막대가 그림 너비 680px 가운데 100px이다.
      scale: { label: "100m", percent: expect.closeTo((100 / 680) * 100, 9) },
      basemapMissing: false,
      heritagePoints: false,
      boundary: false,
    });
    expect(map.removeCount).toBe(1);
    expect(document.body.childElementCount).toBe(0);
  });

  it("그림 크기와 화소 배율, 범위, 그림을 남기는 설정으로 지도를 만든다", async () => {
    await start();
    const map = maps()[0]!;

    expect(map.options).toMatchObject({
      interactive: false,
      trackResize: false,
      fadeDuration: 0,
      pixelRatio: 2,
      canvasContextAttributes: { preserveDrawingBuffer: true },
      attributionControl: { compact: false },
      bounds: pictureBounds([129.3, 35.9, 129.303, 35.902], 500),
      fitBoundsOptions: { padding: 16, maxZoom: 16 },
      bearing: 0,
      pitch: 0,
    });
    const container = map.options["container"] as HTMLElement;
    expect(container.parentElement).toBe(document.body);
    expect(container.style).toMatchObject({ position: "fixed", left: "-10000px", width: "680px", height: "440px" });
    expect(container.getAttribute("aria-hidden")).toBe("true");
    expect(container.hasAttribute("inert")).toBe(true);
    // 지도 화면과 같이 워커 주소를 알려 준 뒤에 만든다.
    expect(setWorkerUrl).toHaveBeenCalledWith(expect.stringContaining("maplibre-gl-worker.mjs"));
    expect(addProtocol).toHaveBeenCalledWith("pmtiles", expect.any(Function));
  });

  it("종합 위험도와 수면, 지정구역과 보호구역, 시 경계를 그리고 하천은 그리지 않는다", async () => {
    await start();
    const map = maps()[0]!;
    await load(map);

    const visibility = (id: string) => map.getLayer(id)?.layout?.["visibility"];
    expect(visibility(LAYER_IDS.grid)).toBe("visible");
    expect(visibility(LAYER_IDS.excluded)).toBe("visible");
    expect(visibility(LAYER_IDS.designated)).toBe("visible");
    expect(visibility(LAYER_IDS.protection)).toBe("visible");
    expect(visibility(LAYER_IDS.waterways)).toBe("none");
    expect(visibility(LAYER_IDS.boundary)).toBe("visible");
    expect(visibility(LAYER_IDS.boundaryCasing)).toBe("visible");
    expect(JSON.stringify(map.getLayer(LAYER_IDS.grid)?.paint?.["fill-color"])).toContain('["get","risk"]');
    // 점무늬(불확실성)는 겹치지 않는다.
    expect(visibility(LAYER_IDS.dots)).toBe("none");
  });

  it("구역은 안쪽을 칠하지 않고 흰 테두리 7px 위의 청록 3.5px 선만 시 경계보다 위, 지명보다 아래에 그린다", async () => {
    await start();
    const map = maps()[0]!;
    await load(map);

    // 옅은 채움도 안쪽의 등급 색을 옮겨 범례와 다르게 보인다.
    const zoneLayers = map.getStyle().layers.filter((layer) => layer.source === "chigis-report-zone");
    expect(zoneLayers.map((layer) => layer.type)).toEqual(["line", "line"]);
    // 지도 화면에서 고른 구역의 선과 같은 굵기다(lib/zone/map-layers.ts).
    expect(map.getLayer("chigis-report-zone-casing")?.paint).toEqual({ "line-color": "#ffffff", "line-width": 7 });
    expect(map.getLayer(ZONE_LINE)?.paint).toEqual({ "line-color": "#0a6652", "line-width": 3.5 });
    expect(map.getSource("chigis-report-zone")?.data).toEqual({ type: "Feature", properties: {}, geometry: SQUARE });
    // 선택한 격자용 레이어로 그리지 않는다.
    expect(map.getSource(LAYER_IDS.selectionSource)?.data).toEqual({ type: "FeatureCollection", features: [] });

    const order = map.getStyle().layers.map((layer) => layer.id);
    const at = (id: string) => order.indexOf(id);
    expect(at(LAYER_IDS.boundaryCasing)).toBeGreaterThan(at(LAYER_IDS.designated));
    expect(at(LAYER_IDS.boundary)).toBeGreaterThan(at(LAYER_IDS.boundaryCasing));
    expect(at("chigis-report-zone-casing")).toBeGreaterThan(at(LAYER_IDS.boundary));
    expect(at(ZONE_LINE)).toBeGreaterThan(at("chigis-report-zone-casing"));
    expect(at(LAYER_IDS.heritageNames)).toBeGreaterThan(at(ZONE_LINE));
    expect(at("place")).toBeGreaterThan(at(ZONE_LINE));
  });

  it("그릴 것의 지도 파일을 아직 받는 중이면 다음에 멈출 때까지 기다린다", async () => {
    const run = await start();
    const map = maps()[0]!;
    await load(map);
    map.loadingSources.add(LAYER_IDS.heritageSource);

    await idle(map);
    expect(run.current()).toBeUndefined();

    map.loadingSources.clear();
    await idle(map);
    expect(run.current()?.status).toBe("ready");
  });

  it.each([
    LAYER_IDS.gridSource,
    LAYER_IDS.excludedSource,
    LAYER_IDS.heritageSource,
    LAYER_IDS.heritagePointsSource,
    LAYER_IDS.boundarySource,
  ])("%s를 받지 못하면 그림을 넣지 않는다", async (sourceId) => {
    const run = await start();
    const map = maps()[0]!;
    await load(map);

    map.emit("error", { sourceId, error: new Error("404") });
    await settle();

    expect(run.current()).toEqual({ status: "failed", reason: "layers" });
    expect(map.removeCount).toBe(1);
    expect(document.body.childElementCount).toBe(0);
  });

  it.each([LAYER_IDS.waterwaysSource, undefined])(
    "그리지 않는 자료(%s)의 오류는 상관하지 않는다",
    async (sourceId) => {
      const run = await start();
      const map = maps()[0]!;
      await load(map);

      map.emit("error", { sourceId, error: new Error("오류") });
      await idle(map);

      expect(run.current()?.status).toBe("ready");
      expect(maps()).toHaveLength(1);
    },
  );

  it("줌이 낮아 지정·보호구역의 위치 점이 그려졌으면 알려 준다(기호에 적는다)", async () => {
    rendered = { [LAYER_IDS.grid]: 1, [LAYER_IDS.heritagePoints]: 3 };
    const run = await start();
    const map = maps()[0]!;
    await load(map);

    await idle(map);

    expect(run.current()).toMatchObject({ status: "ready", heritagePoints: true });
  });

  it("시 경계선이 그림에 그려졌으면 알려 준다(기호와 '색 없음'을 적는다)", async () => {
    rendered = { [LAYER_IDS.grid]: 1, [LAYER_IDS.boundary]: 1 };
    const run = await start();
    const map = maps()[0]!;
    await load(map);

    await idle(map);

    expect(run.current()).toMatchObject({ status: "ready", boundary: true });
    expect(map.queryRenderedFeatures).toHaveBeenCalledWith({ layers: [LAYER_IDS.boundary] });
  });

  it("멈췄는데 위험도 격자가 그려지지 않았으면 그림을 넣지 않는다", async () => {
    rendered = { [LAYER_IDS.grid]: 0 };
    const run = await start();
    const map = maps()[0]!;
    await load(map);

    await idle(map);

    expect(run.current()).toEqual({ status: "failed", reason: "layers" });
    expect(map.queryRenderedFeatures).toHaveBeenCalledWith({ layers: [LAYER_IDS.grid] });
  });

  it("수면 빗금 무늬를 넣지 못하면 그림을 넣지 않는다", async () => {
    missingPatterns = true;
    const run = await start();
    const map = maps()[0]!;

    await load(map);

    expect(run.current()).toEqual({ status: "failed", reason: "layers" });
  });

  it("지도를 만들지 못하면(WebGL 없음) 그 이유를 돌려준다", async () => {
    FakeMap.failOnConstruct = new Error("WebGL을 만들 수 없음");

    const run = await start();

    expect(run.current()).toEqual({ status: "failed", reason: "webgl" });
    expect(document.body.childElementCount).toBe(0);
  });

  it("그리는 중에 WebGL을 잃어도 같은 이유를 돌려준다", async () => {
    const run = await start();
    const map = maps()[0]!;
    await load(map);

    map.emit("webglcontextlost");
    await settle();

    expect(run.current()).toEqual({ status: "failed", reason: "webgl" });
  });

  it("지도 구성요소를 불러오지 못하면 그 이유를 돌려준다", async () => {
    const run = await start({
      loadMaplibre: async () => {
        throw new Error("chunk");
      },
    });

    expect(run.current()).toEqual({ status: "failed", reason: "load" });
    expect(maps()).toHaveLength(0);
  });

  it("출처 표기를 읽지 못하면 출처 없는 그림을 넣지 않는다", async () => {
    const run = await start();
    const map = maps()[0]!;
    await load(map);
    (map.options["container"] as HTMLElement).querySelector(".maplibregl-ctrl-attrib-inner")!.remove();

    await idle(map);

    expect(run.current()).toEqual({ status: "failed", reason: "load" });
  });

  it("지명 글꼴을 받은 뒤에 지도를 만든다(배경지도가 없어도 같다)", async () => {
    let fontReady!: () => void;
    const warmUpFont = () => new Promise<void>((resolve) => (fontReady = resolve));
    await start({
      warmUpFont,
      loadStyle: async () => {
        throw new Error("배경지도 없음");
      },
    });
    expect(maps()).toHaveLength(0);

    fontReady();
    await settle();

    expect(maps()).toHaveLength(1);
  });
});

describe("배경지도를 받지 못할 때", () => {
  it("스타일을 받지 못하면 단색 배경에 그리고 그렇다고 알린다", async () => {
    const run = await start({
      loadStyle: async () => {
        throw new Error("network");
      },
    });
    const map = maps()[0]!;
    expect(map.options["style"]).toEqual(createBlankStyle());
    await load(map);

    await idle(map);

    expect(run.current()).toMatchObject({ status: "ready", basemapMissing: true });
  });

  it("배경지도 소스를 받지 못하면 지도를 없애고 단색 배경에 다시 그린다", async () => {
    const run = await start();
    const first = maps()[0]!;
    await load(first);

    first.emit("error", { sourceId: "openmaptiles", error: new Error("tile") });
    await settle();

    expect(first.removeCount).toBe(1);
    expect(maps()).toHaveLength(2);
    const second = maps()[1]!;
    expect(second.options["style"]).toEqual(createBlankStyle());
    await load(second);
    await idle(second);
    expect(run.current()).toMatchObject({ status: "ready", basemapMissing: true });
    expect(document.body.childElementCount).toBe(0);
  });

  it("배경지도만 오지 않으면 정한 시간 뒤에 단색 배경에 다시 그린다", async () => {
    const run = await start();
    const first = maps()[0]!;
    await load(first);
    first.loadingSources.add("openmaptiles");

    await vi.advanceTimersByTimeAsync(BASEMAP_WAIT_MS - 1);
    expect(maps()).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);

    expect(maps()).toHaveLength(2);
    const second = maps()[1]!;
    await load(second);
    await idle(second);
    expect(run.current()).toMatchObject({ status: "ready", basemapMissing: true });
  });

  it("배경지도 서버가 답하지 않으면 그 글꼴을 기다리는 유산 이름이 있어도 단색 배경에 다시 그린다", async () => {
    const run = await start();
    const first = maps()[0]!;
    await load(first);
    // 지정유산 이름은 배경지도의 글꼴 서버를 쓰므로 함께 끝나지 않는다.
    first.loadingSources.add("openmaptiles");
    first.loadingSources.add(LAYER_IDS.heritagePointsSource);

    await vi.advanceTimersByTimeAsync(BASEMAP_WAIT_MS);

    expect(maps()).toHaveLength(2);
    const second = maps()[1]!;
    await load(second);
    await idle(second);
    expect(run.current()).toMatchObject({ status: "ready", basemapMissing: true });
  });

  it("분석 결과도 아직이면 배경지도를 버리지 않고 마저 기다리다가 시간이 다 되면 그림을 넣지 않는다", async () => {
    const run = await start();
    const map = maps()[0]!;
    await load(map);
    map.loadingSources.add("openmaptiles");
    map.loadingSources.add(LAYER_IDS.gridSource);

    await vi.advanceTimersByTimeAsync(MAP_TIMEOUT_MS - 1);
    expect(maps()).toHaveLength(1);
    expect(run.current()).toBeUndefined();
    await vi.advanceTimersByTimeAsync(1);

    expect(run.current()).toEqual({ status: "failed", reason: "timeout" });
    expect(map.removeCount).toBe(1);
    expect(document.body.childElementCount).toBe(0);
  });
});

describe("숨은 탭과 취소", () => {
  let state: DocumentVisibilityState;

  const show = (next: DocumentVisibilityState) => {
    state = next;
    document.dispatchEvent(new Event("visibilitychange"));
  };

  beforeEach(() => {
    state = "visible";
    vi.spyOn(document, "visibilityState", "get").mockImplementation(() => state);
  });

  it("숨은 탭에서는 지도가 그려지지 않으므로 보일 때까지 시작하지 않고 시간도 재지 않는다", async () => {
    state = "hidden";
    const run = await start();

    await vi.advanceTimersByTimeAsync(MAP_TIMEOUT_MS * 3);
    expect(maps()).toHaveLength(0);
    expect(run.current()).toBeUndefined();

    show("visible");
    await settle();
    expect(maps()).toHaveLength(1);
  });

  it("그리는 동안 숨으면 멈췄다가 다시 보이면 처음부터 잰다", async () => {
    const run = await start();
    await vi.advanceTimersByTimeAsync(15_000);
    show("hidden");
    await vi.advanceTimersByTimeAsync(MAP_TIMEOUT_MS * 3);
    expect(run.current()).toBeUndefined();

    show("visible");
    await vi.advanceTimersByTimeAsync(MAP_TIMEOUT_MS - 1);
    expect(run.current()).toBeUndefined();
    await vi.advanceTimersByTimeAsync(1);

    expect(run.current()).toEqual({ status: "failed", reason: "timeout" });
  });

  it("취소하면 지도를 없앤다", async () => {
    await start();
    const map = maps()[0]!;

    controller.abort();
    await settle();

    expect(map.removeCount).toBe(1);
    expect(document.body.childElementCount).toBe(0);
  });

  it("시작하기 전에 취소하면 지도를 만들지 않는다", async () => {
    controller.abort();

    await start();

    expect(maps()).toHaveLength(0);
  });
});

describe("영어 그림의 유산 이름표", () => {
  const NAMES = "/api/v1/heritage-names";
  const answer = () => jsonResponse({ names: { "00000000000000001": "Test tomb" }, note: "Unofficial English titles." });
  const nameField = (map: PictureMap) => JSON.stringify(map.getLayer(LAYER_IDS.heritageNames)?.layout?.["text-field"]);

  beforeEach(() => {
    resetHeritageNames();
    setLanguage("en");
  });

  afterEach(() => {
    resetHeritageNames();
    vi.unstubAllGlobals();
  });

  /** 지도를 다 그리게 하고 결과를 돌려준다. */
  async function finish(run: Awaited<ReturnType<typeof start>>) {
    await vi.waitFor(() => expect(maps()).toHaveLength(1));
    const map = maps()[0]!;
    await load(map);
    const field = nameField(map);
    await idle(map);
    return { result: run.current(), field };
  }

  it("이름이 늦게 와도 받은 뒤에 지도를 만들어 영어 이름표로 그린다", async () => {
    const waiting = deferred<Response>();
    stubFetch({ [NAMES]: () => waiting.promise });
    const run = await start();
    await vi.advanceTimersByTimeAsync(NAMES_WAIT_MS - 1);
    expect(maps()).toHaveLength(0);

    waiting.resolve(answer());
    const { result, field } = await finish(run);

    expect(field).toContain("Test tomb");
    expect(result).toMatchObject({ status: "ready" });
  });

  it.each([
    ["받지 못해도", () => jsonResponse({ detail: "Internal Server Error" }, { status: 500 })],
    ["오지 않아도 정한 시간 뒤에는", () => new Promise<Response>(() => {})],
  ])("이름을 %s 원래 이름으로 그림을 만든다", async (_when, route) => {
    stubFetch({ [NAMES]: route });
    const run = await start();
    await vi.advanceTimersByTimeAsync(NAMES_WAIT_MS);

    const { result, field } = await finish(run);

    expect(field).toBe(JSON.stringify(["get", "name"]));
    expect(result).toMatchObject({ status: "ready" });
  });

  it("이름을 기다리다 취소하면 지도를 만들지 않는다", async () => {
    stubFetch({ [NAMES]: () => new Promise<Response>(() => {}) });
    const run = await start();

    controller.abort();
    await vi.advanceTimersByTimeAsync(NAMES_WAIT_MS);

    expect(maps()).toHaveLength(0);
    expect(run.current()).toEqual({ status: "failed", reason: "load" });
  });

  it("한국어 화면에서는 이름을 요청하지 않는다", async () => {
    setLanguage("ko");
    const fetchMock = stubFetch({ [NAMES]: answer });
    const { result } = await finish(await start());

    expect(result).toMatchObject({ status: "ready" });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

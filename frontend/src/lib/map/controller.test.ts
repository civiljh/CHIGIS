import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { HISTORY_ID, HistoryLayer } from "@/lib/histmap/layer";
import { makeHistoryMap } from "@/lib/histmap/testing";
import { createBlankStyle, type StyleJson } from "@/lib/map/basemap-style";
import { MAX_BOUNDS, STUDY_AREA_BOUNDS } from "@/lib/map/config";
import {
  MapController,
  type MapControllerCallbacks,
  type MapControllerOptions,
} from "@/lib/map/controller";
import { MAP_LOCALE } from "@/lib/map/locale";
import { OverlayRegistry, type MapOverlay } from "@/lib/map/overlays";
import { TileFailureTracker } from "@/lib/map/tile-failures";
import { messages } from "@/lib/messages";
import {
  FakeMap,
  FakeNavigationControl,
  FakeScaleControl,
  fakeMapLibre,
} from "@/test-utils/fake-maplibre";

const STYLE_URL = "https://styles.example.test/positron";

function standardStyle(): StyleJson {
  return {
    version: 8,
    sources: { openmaptiles: { type: "vector", url: "https://tiles.example.test/planet" } },
    layers: [
      { id: "background", type: "background", paint: { "background-color": "#f2f3f0" } },
      {
        id: "label_city",
        type: "symbol",
        source: "openmaptiles",
        "source-layer": "place",
        layout: { "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"]] },
      },
    ],
  };
}

interface Harness {
  controller: MapController;
  callbacks: { [K in keyof MapControllerCallbacks]: ReturnType<typeof vi.fn<MapControllerCallbacks[K]>> };
  loadStyle: ReturnType<typeof vi.fn<NonNullable<MapControllerOptions["loadStyle"]>>>;
  warmUpFont: ReturnType<typeof vi.fn<() => Promise<unknown>>>;
  container: HTMLElement;
}

function createHarness(overrides: Partial<MapControllerOptions> = {}): Harness {
  const container = document.createElement("div");
  document.body.append(container);
  const callbacks = {
    onPhase: vi.fn<MapControllerCallbacks["onPhase"]>(),
    onRetrying: vi.fn<MapControllerCallbacks["onRetrying"]>(),
    onRetryResult: vi.fn<MapControllerCallbacks["onRetryResult"]>(),
    onPointer: vi.fn<MapControllerCallbacks["onPointer"]>(),
    onViewport: vi.fn<MapControllerCallbacks["onViewport"]>(),
    onClick: vi.fn<MapControllerCallbacks["onClick"]>(),
    onFatal: vi.fn<MapControllerCallbacks["onFatal"]>(),
  };
  const loadStyle = vi.fn<NonNullable<MapControllerOptions["loadStyle"]>>(async () =>
    standardStyle(),
  );
  const warmUpFont = vi.fn<() => Promise<unknown>>(async () => true);
  const controller = new MapController({
    container,
    maplibre: fakeMapLibre,
    styleUrl: STYLE_URL,
    initialBasemap: "standard",
    callbacks,
    loadStyle,
    warmUpFont,
    prefersReducedMotion: () => false,
    ...overrides,
  });
  return { controller, callbacks, loadStyle, warmUpFont, container };
}

/** 스타일이 올라오고 지도가 한가해진 상황을 흉내 낸다. */
function settle(map: FakeMap = FakeMap.last): void {
  map.emit("style.load");
  map.emit("idle");
}

function phases(harness: Harness): string[] {
  return harness.callbacks.onPhase.mock.calls.map(([phase]) => phase);
}

function tileError(map: FakeMap = FakeMap.last): void {
  map.emit("error", { error: new Error("tile"), sourceId: "openmaptiles", tile: {} });
}

/** 취소 신호를 따르며 끝내 응답하지 않는 스타일 요청. */
function hangingLoadStyle(): NonNullable<MapControllerOptions["loadStyle"]> {
  return (_url, { signal }) =>
    new Promise<StyleJson>((_resolve, reject) => {
      signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
    });
}

beforeEach(() => {
  FakeMap.reset();
});

afterEach(() => {
  vi.useRealTimers();
  document.body.replaceChildren();
});

describe("지도 만들기", () => {
  it("받은 스타일과 경주시 범위·줌 한계·한국어 설정으로 지도를 만든다", async () => {
    const harness = createHarness();

    await harness.controller.start();

    const { options } = FakeMap.last;
    expect(harness.loadStyle).toHaveBeenCalledTimes(1);
    expect(harness.loadStyle.mock.calls[0]?.[0]).toBe(STYLE_URL);
    expect(options["container"]).toBe(harness.container);
    expect(options["style"]).toEqual(standardStyle());
    expect(options["bounds"]).toEqual(STUDY_AREA_BOUNDS);
    expect(options["maxBounds"]).toEqual(MAX_BOUNDS);
    expect(options["minZoom"]).toBe(7);
    expect(options["maxZoom"]).toBe(18);
    expect(options["locale"]).toBe(MAP_LOCALE);
    expect(options["attributionControl"]).toEqual({ compact: false });
    expect(String(options["localIdeographFontFamily"])).toContain("IBM Plex Sans KR");
  });

  it("앞서 보던 자리를 주면 경주시 전체가 아니라 그 자리로 만든다", async () => {
    const harness = createHarness({ initialView: { lng: 129.21, lat: 35.83, zoom: 14.5 } });

    await harness.controller.start();

    const { options } = FakeMap.last;
    expect(options["center"]).toEqual([129.21, 35.83]);
    expect(options["zoom"]).toBe(14.5);
    // `bounds`가 있으면 MapLibre는 center와 zoom을 따르지 않는다.
    expect(options).not.toHaveProperty("bounds");
    expect(options["maxBounds"]).toEqual(MAX_BOUNDS);
  });

  it("회전과 기울기를 끈다", async () => {
    const harness = createHarness();

    await harness.controller.start();

    const { options, keyboard, touchZoomRotate } = FakeMap.last;
    expect(options["dragRotate"]).toBe(false);
    expect(options["pitchWithRotate"]).toBe(false);
    expect(options["touchPitch"]).toBe(false);
    expect(options["maxPitch"]).toBe(0);
    expect(keyboard.disableRotation).toHaveBeenCalledTimes(1);
    expect(touchZoomRotate.disableRotation).toHaveBeenCalledTimes(1);
  });

  it("확대·축소(나침반 없이), 경주시 전체 보기, 축척 막대를 단다", async () => {
    const harness = createHarness();

    await harness.controller.start();

    const [navigation, fullView, scale] = FakeMap.last.controls;
    expect(navigation?.control).toBeInstanceOf(FakeNavigationControl);
    expect((navigation?.control as FakeNavigationControl).args).toEqual([{ showCompass: false }]);
    expect(navigation?.position).toBe("top-right");
    expect(fullView?.position).toBe("top-right");
    expect(scale?.control).toBeInstanceOf(FakeScaleControl);
    expect((scale?.control as FakeScaleControl).args).toEqual([{ maxWidth: 120, unit: "metric" }]);
    // 출처 표기와 같은 모서리라 그 위에 쌓여 겹치지 않는다.
    expect(scale?.position).toBe("bottom-right");
    expect(FakeMap.last.controls).toHaveLength(3);
  });

  it("경주시 전체 보기 버튼을 누르면 경주시 범위로 이동한다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    const fullViewElement = FakeMap.last.controls[1]?.control.onAdd?.(FakeMap.last);

    fullViewElement?.querySelector("button")?.click();

    expect(FakeMap.last.fitBounds).toHaveBeenCalledWith(STUDY_AREA_BOUNDS, {
      padding: 0,
      duration: 600,
    });
  });

  it("지도 캔버스를 설명 요소와 연결한다", async () => {
    const harness = createHarness({ describedBy: "map-description" });

    await harness.controller.start();

    expect(FakeMap.last.canvas.getAttribute("aria-describedby")).toBe("map-description");
  });

  it("글꼴을 받을 때까지 기다린 뒤 지도를 만든다", async () => {
    let finishFont: (value: boolean) => void = () => undefined;
    const harness = createHarness({
      warmUpFont: () =>
        new Promise<boolean>((resolve) => {
          finishFont = resolve;
        }),
    });

    const started = harness.controller.start();
    await vi.waitFor(() => expect(harness.loadStyle).toHaveBeenCalled());
    await Promise.resolve();
    expect(FakeMap.instances).toHaveLength(0);

    finishFont(true);
    await started;

    expect(FakeMap.instances).toHaveLength(1);
  });

  it("글꼴 준비가 실패해도 지도는 만든다", async () => {
    const harness = createHarness({
      warmUpFont: async () => {
        throw new Error("font");
      },
    });

    await harness.controller.start();

    expect(FakeMap.instances).toHaveLength(1);
  });

  it("start는 한 번만 실행된다", async () => {
    const harness = createHarness();

    await harness.controller.start();
    await harness.controller.start();

    expect(FakeMap.instances).toHaveLength(1);
    expect(harness.loadStyle).toHaveBeenCalledTimes(1);
  });

  it("지도를 만들 수 없으면(WebGL 등) 오류를 알리고 멈춘다", async () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    FakeMap.failOnConstruct = new Error("WebGL을 쓸 수 없다");
    const harness = createHarness();

    await harness.controller.start();

    expect(harness.callbacks.onFatal).toHaveBeenCalledWith(messages.map.fatal);
    expect(phases(harness)).not.toContain("ready");
    expect(consoleError).toHaveBeenCalled();
    expect(() => harness.controller.dispose()).not.toThrow();
  });
});

describe("상태 전환", () => {
  it("처음에는 loading이고, 스타일과 첫 한가한 순간이 모두 지나야 ready가 된다", async () => {
    const harness = createHarness();

    await harness.controller.start();
    expect(phases(harness)).toEqual(["loading"]);

    // 스타일이 올라오기 전의 idle은 무시한다
    FakeMap.last.emit("idle");
    expect(phases(harness)).toEqual(["loading"]);

    settle();
    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("ready가 된 뒤의 idle은 상태를 다시 알리지 않는다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();

    FakeMap.last.emit("idle");
    FakeMap.last.emit("idle");

    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("스타일을 받지 못하면 fallback이 되고 단색 배경으로 지도를 만든다", async () => {
    const harness = createHarness({
      loadStyle: async () => {
        throw new Error("network");
      },
    });

    await harness.controller.start();
    settle();

    expect(phases(harness)).toEqual(["loading", "fallback", "fallback"]);
    expect(FakeMap.last.options["style"]).toEqual(createBlankStyle());
  });

  it("스타일을 받지 못하면 글꼴을 기다리지 않는다", async () => {
    const harness = createHarness({
      loadStyle: async () => {
        throw new Error("network");
      },
      warmUpFont: () => new Promise<boolean>(() => undefined),
    });

    await harness.controller.start();

    expect(FakeMap.instances).toHaveLength(1);
  });

  it("시작할 때부터 배경 없음이면 스타일을 받지 않고 ready가 된다", async () => {
    const harness = createHarness({ initialBasemap: "none" });

    await harness.controller.start();
    settle();

    expect(harness.loadStyle).not.toHaveBeenCalled();
    expect(FakeMap.last.options["style"]).toEqual(createBlankStyle());
    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("스타일을 받는 동안 배경 없음을 고르면 그 선택대로 지도를 만든다", async () => {
    let resolveStyle: (style: StyleJson) => void = () => undefined;
    const harness = createHarness({
      loadStyle: () =>
        new Promise<StyleJson>((resolve) => {
          resolveStyle = resolve;
        }),
    });

    const started = harness.controller.start();
    harness.controller.setBasemap("none");
    resolveStyle(standardStyle());
    await started;
    settle();

    expect(FakeMap.last.options["style"]).toEqual(createBlankStyle());
    expect(phases(harness)).toEqual(["loading", "ready"]);
  });
});

describe("마우스와 보기", () => {
  it("마우스 위치를 알리고, 지도를 벗어나면 null을 알린다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    harness.callbacks.onPointer.mockClear();

    FakeMap.last.emit("mousemove", { point: { x: 10, y: 10 }, lngLat: { lng: 129.1, lat: 35.9 } });
    FakeMap.last.emit("mouseout");

    expect(harness.callbacks.onPointer.mock.calls).toEqual([[{ lng: 129.1, lat: 35.9 }], [null]]);
  });

  it("만들자마자 중심과 줌을 알리고, 움직일 때마다 다시 알린다", async () => {
    const harness = createHarness();
    await harness.controller.start();

    expect(harness.callbacks.onViewport).toHaveBeenLastCalledWith({
      lng: 129.2247,
      lat: 35.8562,
      zoom: 10.4,
    });

    FakeMap.last.center = { lng: 129.3, lat: 35.7 };
    FakeMap.last.zoom = 12;
    FakeMap.last.emit("move");

    expect(harness.callbacks.onViewport).toHaveBeenLastCalledWith({
      lng: 129.3,
      lat: 35.7,
      zoom: 12,
    });
  });
});

describe("조작", () => {
  it("fit은 경주시 전체로 이동하고, 움직임 줄이기 설정에서는 애니메이션이 없다", async () => {
    const reduced = createHarness({ prefersReducedMotion: () => true });
    await reduced.controller.start();

    reduced.controller.fit();

    expect(FakeMap.last.fitBounds).toHaveBeenCalledWith(STUDY_AREA_BOUNDS, {
      padding: 0,
      duration: 0,
    });
  });

  it("resize는 지도에 크기 변경을 알린다. 지도가 없어도 오류가 없다", async () => {
    const harness = createHarness();
    expect(() => harness.controller.resize()).not.toThrow();
    await harness.controller.start();

    harness.controller.resize();

    expect(FakeMap.last.resize).toHaveBeenCalledTimes(1);
  });
});

describe("배경지도 실패 감시", () => {
  it("배경지도 타일 요청이 연달아 실패하면 단색 배경으로 바꾸고 fallback이 된다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    FakeMap.last.styleCalls.length = 0;

    for (let i = 0; i < 3; i += 1) tileError();
    expect(phases(harness)).toEqual(["loading", "ready"]);

    tileError();

    expect(phases(harness)).toEqual(["loading", "ready", "fallback"]);
    expect(FakeMap.last.styleCalls).toHaveLength(1);
    expect(FakeMap.last.styleCalls[0]).toEqual({
      style: createBlankStyle(),
      options: { diff: false },
    });
  });

  it("안내가 한 번 뜬 뒤에는 오류가 더 와도 다시 알리거나 스타일을 또 바꾸지 않는다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    for (let i = 0; i < 4; i += 1) tileError();
    const stylesAfterFallback = FakeMap.last.styleCalls.length;
    const phaseCalls = phases(harness).length;

    for (let i = 0; i < 20; i += 1) tileError();
    settle();

    expect(FakeMap.last.styleCalls).toHaveLength(stylesAfterFallback);
    // 단색 배경 스타일이 올라와 idle이 오면 fallback을 한 번 확인할 뿐이다
    expect(phases(harness).slice(phaseCalls)).toEqual(["fallback"]);
  });

  it("중간에 타일이 하나라도 도착하면 실패 횟수를 처음부터 센다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();

    for (let i = 0; i < 3; i += 1) tileError();
    FakeMap.last.emit("sourcedata", { sourceId: "openmaptiles", tile: {}, sourceDataType: "content" });
    for (let i = 0; i < 3; i += 1) tileError();

    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("글꼴·아이콘처럼 소스가 없는 오류는 세지 않는다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();

    for (let i = 0; i < 20; i += 1) {
      FakeMap.last.emit("error", { error: new Error("glyph") });
    }

    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("소스 자체(타일 정보)를 받지 못하면 곧바로 fallback이 된다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();

    FakeMap.last.emit("error", { error: new Error("tilejson"), sourceId: "openmaptiles" });

    expect(phases(harness)).toEqual(["loading", "ready", "fallback"]);
  });

  it("배경 없음을 고른 상태에서는 오류를 세지 않는다", async () => {
    const harness = createHarness({ initialBasemap: "none" });
    await harness.controller.start();
    settle();

    for (let i = 0; i < 10; i += 1) tileError();

    expect(phases(harness)).toEqual(["loading", "ready"]);
    expect(FakeMap.last.styleCalls).toHaveLength(0);
  });

  it("스타일을 적용한 뒤 지정한 시간 안에 아무 데이터도 오지 않으면 fallback이 된다", async () => {
    vi.useFakeTimers();
    const harness = createHarness({ watchdogMs: 1000 });
    await harness.controller.start();

    await vi.advanceTimersByTimeAsync(999);
    expect(phases(harness)).toEqual(["loading"]);

    await vi.advanceTimersByTimeAsync(1);
    expect(phases(harness)).toEqual(["loading", "fallback"]);
  });

  it("데이터가 하나라도 도착했거나 한가해졌다면 시간이 지나도 fallback이 되지 않는다", async () => {
    vi.useFakeTimers();
    const arrived = createHarness({ watchdogMs: 1000 });
    await arrived.controller.start();
    FakeMap.last.emit("sourcedata", { sourceId: "openmaptiles", sourceDataType: "metadata" });
    await vi.advanceTimersByTimeAsync(5000);
    expect(phases(arrived)).toEqual(["loading"]);
    arrived.controller.dispose();

    FakeMap.reset();
    const idle = createHarness({ watchdogMs: 1000 });
    await idle.controller.start();
    settle();
    await vi.advanceTimersByTimeAsync(5000);
    expect(phases(idle)).toEqual(["loading", "ready"]);
  });

  it("정리하면 감시 타이머도 남지 않는다", async () => {
    vi.useFakeTimers();
    const harness = createHarness({ watchdogMs: 1000 });
    await harness.controller.start();

    harness.controller.dispose();

    expect(vi.getTimerCount()).toBe(0);
  });

  it("실패 판단 기준을 바꿀 수 있다", async () => {
    const harness = createHarness({ createTracker: () => new TileFailureTracker({ threshold: 2 }) });
    await harness.controller.start();
    settle();

    tileError();
    tileError();

    expect(phases(harness)).toEqual(["loading", "ready", "fallback"]);
  });
});

describe("다시 시도", () => {
  async function inFallback(loadStyle: Harness["loadStyle"]): Promise<Harness> {
    const harness = createHarness({ loadStyle });
    await harness.controller.start();
    settle();
    return harness;
  }

  it("받기에 성공하면 일반 지도로 되돌아가고 안내가 사라질 상태(loading → ready)가 된다", async () => {
    const loadStyle = vi
      .fn<NonNullable<MapControllerOptions["loadStyle"]>>()
      .mockRejectedValueOnce(new Error("network"))
      .mockResolvedValue(standardStyle());
    const harness = await inFallback(loadStyle);
    FakeMap.last.styleCalls.length = 0;
    harness.callbacks.onPhase.mockClear();

    await harness.controller.retry();

    expect(loadStyle).toHaveBeenCalledTimes(2);
    expect(harness.callbacks.onRetrying.mock.calls).toEqual([[true], [false]]);
    expect(harness.callbacks.onRetryResult).toHaveBeenCalledWith(true);
    expect(phases(harness)).toEqual(["loading"]);
    expect(FakeMap.last.styleCalls).toEqual([{ style: standardStyle(), options: { diff: false } }]);

    settle();
    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("다시 받지 못하면 fallback을 유지하고 실패를 알린다", async () => {
    const loadStyle = vi
      .fn<NonNullable<MapControllerOptions["loadStyle"]>>()
      .mockRejectedValue(new Error("network"));
    const harness = await inFallback(loadStyle);
    FakeMap.last.styleCalls.length = 0;
    harness.callbacks.onPhase.mockClear();

    await harness.controller.retry();

    expect(harness.callbacks.onRetrying.mock.calls).toEqual([[true], [false]]);
    expect(harness.callbacks.onRetryResult).toHaveBeenCalledWith(false);
    expect(harness.callbacks.onPhase).not.toHaveBeenCalled();
    expect(FakeMap.last.styleCalls).toHaveLength(0);
  });

  it("실패한 뒤 다시 시도해 성공할 수 있다", async () => {
    const loadStyle = vi
      .fn<NonNullable<MapControllerOptions["loadStyle"]>>()
      .mockRejectedValueOnce(new Error("first"))
      .mockRejectedValueOnce(new Error("second"))
      .mockResolvedValue(standardStyle());
    const harness = await inFallback(loadStyle);

    await harness.controller.retry();
    await harness.controller.retry();

    expect(harness.callbacks.onRetryResult.mock.calls).toEqual([[false], [true]]);
  });

  it("이미 받아 둔 스타일이 있어도 다시 시도하면 새로 받는다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    for (let i = 0; i < 4; i += 1) tileError();
    settle();
    expect(harness.loadStyle).toHaveBeenCalledTimes(1);

    await harness.controller.retry();

    expect(harness.loadStyle).toHaveBeenCalledTimes(2);
  });

  it("fallback이 아니면 아무것도 하지 않는다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();

    await harness.controller.retry();

    expect(harness.loadStyle).toHaveBeenCalledTimes(1);
    expect(harness.callbacks.onRetrying).not.toHaveBeenCalled();
  });

  it("진행 중에 다시 누르면 요청을 하나만 보낸다", async () => {
    let resolveStyle: (style: StyleJson) => void = () => undefined;
    const loadStyle = vi
      .fn<NonNullable<MapControllerOptions["loadStyle"]>>()
      .mockRejectedValueOnce(new Error("network"))
      .mockImplementation(
        () =>
          new Promise<StyleJson>((resolve) => {
            resolveStyle = resolve;
          }),
      );
    const harness = await inFallback(loadStyle);

    const first = harness.controller.retry();
    const second = harness.controller.retry();
    resolveStyle(standardStyle());
    await Promise.all([first, second]);

    expect(loadStyle).toHaveBeenCalledTimes(2);
    expect(harness.callbacks.onRetrying.mock.calls).toEqual([[true], [false]]);
  });

  it("받는 동안 정리되면 이후 콜백을 부르지 않는다", async () => {
    const loadStyle = vi
      .fn<NonNullable<MapControllerOptions["loadStyle"]>>()
      .mockRejectedValueOnce(new Error("network"))
      .mockImplementation(hangingLoadStyle());
    const harness = await inFallback(loadStyle);
    harness.callbacks.onRetrying.mockClear();

    const retrying = harness.controller.retry();
    harness.controller.dispose();
    await retrying;

    expect(harness.callbacks.onRetrying.mock.calls).toEqual([[true]]);
    expect(harness.callbacks.onRetryResult).not.toHaveBeenCalled();
  });
});

describe("배경지도 선택", () => {
  it("배경 없음을 고르면 스타일을 다시 받지 않고 단색 배경으로 바꾼다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    FakeMap.last.styleCalls.length = 0;

    harness.controller.setBasemap("none");

    expect(phases(harness)).toEqual(["loading", "ready", "loading"]);
    expect(FakeMap.last.styleCalls).toEqual([{ style: createBlankStyle(), options: { diff: false } }]);
    settle();
    expect(phases(harness)).toEqual(["loading", "ready", "loading", "ready"]);
    expect(harness.loadStyle).toHaveBeenCalledTimes(1);
  });

  it("일반 지도로 돌아올 때는 받아 둔 스타일을 다시 쓴다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    harness.controller.setBasemap("none");
    settle();
    FakeMap.last.styleCalls.length = 0;

    harness.controller.setBasemap("standard");
    await vi.waitFor(() => expect(FakeMap.last.styleCalls).toHaveLength(1));
    settle();

    expect(harness.loadStyle).toHaveBeenCalledTimes(1);
    expect(FakeMap.last.styleCalls[0]).toEqual({ style: standardStyle(), options: { diff: false } });
    expect(phases(harness).at(-1)).toBe("ready");
  });

  it("스타일을 받은 적이 없으면(처음부터 배경 없음) 일반 지도를 고를 때 받아 온다", async () => {
    const harness = createHarness({ initialBasemap: "none" });
    await harness.controller.start();
    settle();

    harness.controller.setBasemap("standard");
    await vi.waitFor(() => expect(FakeMap.last.styleCalls).toHaveLength(1));

    expect(harness.loadStyle).toHaveBeenCalledTimes(1);
  });

  it("일반 지도를 받지 못하면 fallback이 된다", async () => {
    const harness = createHarness({
      initialBasemap: "none",
      loadStyle: async () => {
        throw new Error("network");
      },
    });
    await harness.controller.start();
    settle();

    harness.controller.setBasemap("standard");
    await vi.waitFor(() => expect(phases(harness)).toContain("fallback"));

    expect(FakeMap.last.styleCalls.at(-1)?.style).toEqual(createBlankStyle());
  });

  it("같은 값을 고르면 아무것도 하지 않는다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    FakeMap.last.styleCalls.length = 0;

    harness.controller.setBasemap("standard");

    expect(FakeMap.last.styleCalls).toHaveLength(0);
  });

  it("받는 도중 배경 없음으로 바꾸면 요청을 취소한다", async () => {
    let signal: AbortSignal | undefined;
    const harness = createHarness({
      initialBasemap: "none",
      loadStyle: (_url, options) => {
        signal = options.signal;
        return hangingLoadStyle()(_url, options);
      },
    });
    await harness.controller.start();
    settle();

    harness.controller.setBasemap("standard");
    await vi.waitFor(() => expect(signal).toBeDefined());
    harness.controller.setBasemap("none");

    expect(signal?.aborted).toBe(true);
    expect(phases(harness).at(-1)).toBe("loading");
  });
});

describe("정리", () => {
  it("지도를 만들기 전에 정리하면 스타일 요청을 취소하고 지도를 만들지 않는다", async () => {
    let signal: AbortSignal | undefined;
    const harness = createHarness({
      loadStyle: (url, options) => {
        signal = options.signal;
        return hangingLoadStyle()(url, options);
      },
    });

    const started = harness.controller.start();
    await vi.waitFor(() => expect(signal).toBeDefined());
    harness.controller.dispose();
    await started;

    expect(signal?.aborted).toBe(true);
    expect(FakeMap.instances).toHaveLength(0);
    expect(phases(harness)).toEqual(["loading"]);
  });

  it("지도를 만든 뒤 정리하면 map.remove()를 한 번 부르고, 이후 이벤트는 무시한다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    const map = FakeMap.last;
    harness.callbacks.onPointer.mockClear();
    harness.callbacks.onViewport.mockClear();
    harness.callbacks.onPhase.mockClear();

    harness.controller.dispose();
    harness.controller.dispose();
    map.emit("mousemove", { point: { x: 10, y: 10 }, lngLat: { lng: 129, lat: 35 } });
    map.emit("move");
    map.emit("idle");
    for (let i = 0; i < 5; i += 1) tileError(map);

    expect(map.removeCount).toBe(1);
    expect(harness.callbacks.onPointer).not.toHaveBeenCalled();
    expect(harness.callbacks.onViewport).not.toHaveBeenCalled();
    expect(harness.callbacks.onPhase).not.toHaveBeenCalled();
  });

  it("정리한 뒤에는 조작 요청을 무시한다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    const map = FakeMap.last;
    harness.controller.dispose();

    harness.controller.fit();
    harness.controller.resize();
    harness.controller.setBasemap("none");
    await harness.controller.retry();

    expect(map.fitBounds).not.toHaveBeenCalled();
    expect(map.resize).not.toHaveBeenCalled();
    expect(map.styleCalls).toHaveLength(0);
  });

  it("React StrictMode처럼 만들고 곧바로 정리한 뒤 다시 만들면 지도는 하나만 남는다", async () => {
    const container = document.createElement("div");
    document.body.append(container);
    const signals: AbortSignal[] = [];
    const loadStyle: NonNullable<MapControllerOptions["loadStyle"]> = async (_url, { signal }) => {
      signals.push(signal);
      await Promise.resolve();
      if (signal.aborted) throw new DOMException("aborted", "AbortError");
      return standardStyle();
    };
    const first = createHarness({ container, loadStyle });
    const second = createHarness({ container, loadStyle });

    const firstStart = first.controller.start();
    first.controller.dispose();
    const secondStart = second.controller.start();
    await Promise.all([firstStart, secondStart]);

    expect(signals[0]?.aborted).toBe(true);
    expect(signals[1]?.aborted).toBe(false);
    expect(FakeMap.instances).toHaveLength(1);
    expect(FakeMap.instances[0]?.removeCount).toBe(0);
    expect(first.callbacks.onPhase.mock.calls.map(([phase]) => phase)).toEqual(["loading"]);

    second.controller.dispose();
    expect(FakeMap.instances[0]?.removeCount).toBe(1);
  });
});

function fakeOverlay() {
  return { attach: vi.fn<MapOverlay["attach"]>(), detach: vi.fn<MapOverlay["detach"]>() };
}

const layerIds = (map: FakeMap = FakeMap.last): string[] => map.layers.map((layer) => layer.id);

describe("지도에 끼워 넣는 그림", () => {
  async function withOverlays() {
    const overlays = new OverlayRegistry();
    const base = fakeOverlay();
    const top = fakeOverlay();
    overlays.register(base, "base");
    overlays.register(top);
    const harness = createHarness({ overlays });
    await harness.controller.start();
    return { harness, overlays, base, top };
  }

  it("스타일이 올라오면 지명 아래에 자리 표시 레이어를 넣고, 바탕 그림은 그 아래에·그 밖은 지명 아래에 붙인다", async () => {
    const { base, top } = await withOverlays();
    expect(base.attach).not.toHaveBeenCalled();

    FakeMap.last.emit("style.load");

    expect(layerIds()).toEqual(["background", "chigis-backdrop-anchor", "chigis-anchor", "label_city"]);
    expect(base.attach).toHaveBeenCalledExactlyOnceWith(FakeMap.last, "chigis-anchor");
    expect(top.attach).toHaveBeenCalledExactlyOnceWith(FakeMap.last, "label_city");
  });

  it("배경지도를 바꿔도, 대체 배경으로 넘어가도 다시 붙인다. 등록을 풀면 한 번 지운다", async () => {
    const overlays = new OverlayRegistry();
    const overlay = fakeOverlay();
    const unregister = overlays.register(overlay);
    const harness = createHarness({ overlays });
    await harness.controller.start();
    settle();

    harness.controller.setBasemap("none");
    settle();
    expect(overlay.attach).toHaveBeenLastCalledWith(FakeMap.last, undefined);

    harness.controller.setBasemap("standard");
    await vi.waitFor(() => expect(FakeMap.last.styleCalls).toHaveLength(2));
    settle();
    expect(overlay.attach).toHaveBeenLastCalledWith(FakeMap.last, "label_city");

    tileError();
    tileError();
    tileError();
    tileError();
    settle();
    expect(overlay.attach).toHaveBeenCalledTimes(4);
    expect(layerIds()).toEqual(["background", "chigis-backdrop-anchor", "chigis-anchor"]);

    unregister();
    expect(overlay.detach).toHaveBeenCalledExactlyOnceWith(FakeMap.last);
  });

  it("뒤에 까는 과거 지도는 늦게 넣어도 바탕 그림 아래에 들어가고, 배경을 바꿔도 남으며, 실패해도 배경지도 실패가 아니다", async () => {
    const overlays = new OverlayRegistry();
    overlays.register(
      {
        attach: (map, beforeId) => void map.addLayer({ id: "chigis-base", type: "background" }, beforeId),
        detach: (map) => void map.removeLayer("chigis-base"),
      },
      "base",
    );
    const harness = createHarness({ overlays });
    await harness.controller.start();
    settle();
    const onTileError = vi.fn();

    overlays.register(new HistoryLayer(makeHistoryMap(), 0.7, onTileError), "backdrop");

    const order = [HISTORY_ID, "chigis-backdrop-anchor", "chigis-base", "chigis-anchor"];
    expect(layerIds()).toEqual(["background", ...order, "label_city"]);
    for (let i = 0; i < 10; i += 1) FakeMap.last.emit("error", { error: new Error("tile"), sourceId: HISTORY_ID, tile: {} });
    expect(phases(harness)).toEqual(["loading", "ready"]);
    expect(onTileError).toHaveBeenLastCalledWith(true);

    harness.controller.setBasemap("none");
    settle();
    expect(layerIds()).toEqual(["background", ...order]);
  });

  it("지도를 정리하면 지우라고 하지 않고, 다음 지도에 다시 붙인다", async () => {
    const overlays = new OverlayRegistry();
    const overlay = fakeOverlay();
    overlays.register(overlay);
    const first = createHarness({ overlays });
    await first.controller.start();
    settle();
    first.controller.dispose();
    expect(overlay.detach).not.toHaveBeenCalled();

    const second = createHarness({ overlays });
    await second.controller.start();
    settle();
    expect(overlay.attach).toHaveBeenCalledTimes(2);
    expect(overlay.attach).toHaveBeenLastCalledWith(FakeMap.last, "label_city");
  });
});

describe("앱이 더한 소스", () => {
  async function ready() {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    FakeMap.last.addSource("chigis-grid", { type: "vector" });
    FakeMap.last.addSource("zone-drawing", { type: "geojson" });
    return harness;
  }

  it("오류를 배경지도의 것으로 세지 않는다", async () => {
    const harness = await ready();
    for (let i = 0; i < 10; i += 1) {
      FakeMap.last.emit("error", { error: new Error("tile"), sourceId: "chigis-grid", tile: {} });
      FakeMap.last.emit("error", { error: new Error("data"), sourceId: "zone-drawing" });
    }
    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("성공해도 배경지도 실패 횟수를 되돌리지 않는다", async () => {
    const harness = await ready();
    for (let i = 0; i < 3; i += 1) tileError();
    FakeMap.last.emit("sourcedata", { sourceId: "chigis-grid", tile: {}, sourceDataType: "content" });
    tileError();
    expect(phases(harness)).toEqual(["loading", "ready", "fallback"]);
  });

  it("앱의 지도 파일만 도착해서는 감시 시간을 넘긴다", async () => {
    vi.useFakeTimers();
    const harness = createHarness({ watchdogMs: 1000 });
    await harness.controller.start();
    FakeMap.last.emit("sourcedata", { sourceId: "chigis-grid", tile: {}, sourceDataType: "content" });
    await vi.advanceTimersByTimeAsync(1000);
    expect(phases(harness)).toEqual(["loading", "fallback"]);
  });

  it("배경지도 소스가 모두 로드되면 앱의 지도 파일을 기다리지 않고 ready가 된다", async () => {
    const harness = createHarness();
    await harness.controller.start();
    const map = FakeMap.last;
    map.emit("style.load");
    map.loadingSources.add("openmaptiles");
    map.emit("sourcedata", { sourceId: "openmaptiles", tile: {}, sourceDataType: "content" });
    expect(phases(harness)).toEqual(["loading"]);

    map.loadingSources.delete("openmaptiles");
    map.emit("sourcedata", { sourceId: "openmaptiles", tile: {}, sourceDataType: "content" });
    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("배경 없음은 배경지도 소스가 없으므로 스타일이 올라오면 바로 ready가 된다", async () => {
    const harness = createHarness({ initialBasemap: "none" });
    await harness.controller.start();
    FakeMap.last.emit("style.load");
    expect(phases(harness)).toEqual(["loading", "ready"]);
  });

  it("소스가 없는 오류(스타일 검증 등)는 콘솔에 남긴다", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const harness = createHarness();
    await harness.controller.start();
    settle();

    FakeMap.last.emit("error", { error: new Error("layers.x: unknown property") });

    expect(warn).toHaveBeenCalledWith("지도에서 오류가 났습니다.", "layers.x: unknown property");
    warn.mockRestore();
  });
});

describe("클릭과 이동", () => {
  it("지도를 누른 위치를 알린다", async () => {
    const harness = createHarness();
    await harness.controller.start();

    FakeMap.last.emit("click", { lngLat: { lng: 129.21, lat: 35.84 } });

    expect(harness.callbacks.onClick).toHaveBeenCalledExactlyOnceWith({ lng: 129.21, lat: 35.84 });
  });

  it("지도 가운데 좌표를 준다. 지도가 없으면 null", async () => {
    const harness = createHarness();
    expect(harness.controller.center()).toBeNull();
    await harness.controller.start();
    expect(harness.controller.center()).toEqual({ lng: 129.2247, lat: 35.8562 });
  });

  it("범위로 옮기되 줌 16보다 확대하지 않는다. 움직임 줄이기에서는 바로 옮긴다", async () => {
    const harness = createHarness({ prefersReducedMotion: () => true });
    await harness.controller.start();

    harness.controller.fitTo([129.2, 35.8, 129.3, 35.9]);

    expect(FakeMap.last.fitBounds).toHaveBeenCalledExactlyOnceWith(
      [
        [129.2, 35.8],
        [129.3, 35.9],
      ],
      { padding: 32, maxZoom: 16, duration: 0 },
    );
  });

  it("지도를 만들기 전에 부탁한 범위는 만든 뒤에 옮긴다", async () => {
    const harness = createHarness();
    harness.controller.fitTo([129.2, 35.8, 129.3, 35.9]);

    await harness.controller.start();

    expect(FakeMap.last.fitBounds).toHaveBeenCalledOnce();
  });
});

describe("지도가 움직이거나 크기가 바뀔 때의 커서 좌표", () => {
  async function pointing() {
    const harness = createHarness();
    await harness.controller.start();
    settle();
    const map = FakeMap.last;
    map.emit("mousemove", { point: { x: 500, y: 200 }, lngLat: { lng: 129.3, lat: 35.9 } });
    harness.callbacks.onPointer.mockClear();
    return { harness, map };
  }

  it("마우스가 그대로면 같은 화면 자리의 좌표를 다시 구해 알린다", async () => {
    const { harness, map } = await pointing();
    map.center = { lng: 129.1, lat: 35.8 };

    map.emit("move");

    expect(map.unproject).toHaveBeenLastCalledWith([500, 200]);
    expect(harness.callbacks.onPointer.mock.calls).toEqual([
      [{ lng: expect.closeTo(129.2, 6), lat: expect.closeTo(35.9, 6) }],
    ]);
  });

  it("지도 칸의 왼쪽 끝이 옮겨져도 마우스가 있는 화면 자리를 따른다", async () => {
    const { map } = await pointing();
    map.setCanvasBox(264, 0, 536, 600);

    map.emit("move");

    expect(map.unproject).toHaveBeenLastCalledWith([236, 200]);
  });

  it("그 자리가 줄어든 지도 밖이 되면 좌표를 지우고, 지도가 다시 커져도 알리지 않는다", async () => {
    const { harness, map } = await pointing();
    map.setCanvasBox(0, 0, 400, 600);
    map.emit("move");
    expect(harness.callbacks.onPointer.mock.calls).toEqual([[null]]);

    map.setCanvasBox(0, 0, 800, 600);
    map.emit("move");
    expect(harness.callbacks.onPointer.mock.calls).toEqual([[null]]);
  });

  it("마우스가 지도를 벗어났거나 지도를 정리한 뒤에는 움직여도 알리지 않는다", async () => {
    const { harness, map } = await pointing();
    map.emit("mouseout");
    harness.callbacks.onPointer.mockClear();
    map.emit("move");
    expect(harness.callbacks.onPointer).not.toHaveBeenCalled();

    map.emit("mousemove", { point: { x: 500, y: 200 }, lngLat: { lng: 129.3, lat: 35.9 } });
    harness.controller.dispose();
    harness.callbacks.onPointer.mockClear();
    map.emit("move");
    expect(harness.callbacks.onPointer).not.toHaveBeenCalled();
  });
});

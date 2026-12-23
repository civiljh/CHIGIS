/**
 * 그리기 도구를 실제 Terra Draw와 MapLibre 어댑터로 가짜 지도에 붙인다.
 * 흰 테두리 레이어의 자리와 굵기, 치웠을 때 남는 것이 없는지를 본다.
 */
import type { Map as MapLibreMap } from "maplibre-gl";
import { beforeAll, describe, expect, it, onTestFinished, vi } from "vitest";
import { loadTerraDrawEngine, type DrawEngine, type DrawEngineFactory } from "@/lib/zone/draw-engine";
import { ZoneLayers } from "@/lib/zone/map-layers";
import { SQUARE } from "@/lib/zone/testing";
import { FakeMap } from "@/test-utils/fake-maplibre";

/** 어댑터가 더 쓰는 것을 보탠다. 화면의 1px은 0.0001도다. */
class AdapterMap extends FakeMap {
  readonly version = "6.22.0";
  readonly container = document.createElement("div");
  readonly dragPan = { isEnabled: () => true, enable: vi.fn(), disable: vi.fn() };
  readonly dragRotate = { isEnabled: () => false, enable: vi.fn(), disable: vi.fn() };
  readonly doubleClickZoom = { enable: vi.fn(), disable: vi.fn() };

  constructor() {
    super({ style: {} });
    Object.assign(this, {
      unproject: ({ x, y }: { x: number; y: number }) => ({ lng: 129.3 + x / 10_000, lat: 35.9 - y / 10_000 }),
    });
  }

  getContainer(): HTMLElement {
    return this.container;
  }

  project({ lng, lat }: { lng: number; lat: number }): { x: number; y: number } {
    return { x: (lng - 129.3) * 10_000, y: (35.9 - lat) * 10_000 };
  }
}

const events = { onFinish: vi.fn(), onChange: vi.fn(), onNotice: vi.fn() };
let factory: DrawEngineFactory;

beforeAll(async () => {
  factory = await loadTerraDrawEngine();
});

function mount(): { map: AdapterMap; engine: DrawEngine } {
  const map = new AdapterMap();
  return { map, engine: factory(map as unknown as MapLibreMap, events) };
}

/** 저장한 구역의 레이어에서 "선택한 구역"의 굵기 */
function savedWidth(layer: "chigis-zones-casing" | "chigis-zones-line"): unknown {
  const map = new FakeMap({ style: {} });
  new ZoneLayers({ zones: [], selectedId: null, hiddenId: null }).attach(map as unknown as MapLibreMap, undefined);
  return (map.getLayer(layer)!.paint!["line-width"] as unknown[])[2];
}

const drawLayerIds = (map: AdapterMap) => map.layers.map((layer) => layer.id).filter((id) => id.startsWith("chigis-draw"));
const drawSourceIds = (map: AdapterMap) => [...map.sources.keys()].filter((id) => id.startsWith("chigis-draw"));

/** 도구가 다음 그림 틀에 지도로 넘긴 면의 선 굵기 */
async function drawnLineWidth(map: AdapterMap): Promise<unknown> {
  await new Promise((resolve) => requestAnimationFrame(resolve));
  const data = map.getSource("chigis-draw-polygon")!.data as { features: { properties: Record<string, unknown> }[] };
  return data.features[0]?.properties["polygonOutlineWidth"];
}

/** 지도 그림판을 왼쪽 단추로 한 번 누른다. */
function press(map: AdapterMap, x: number, y: number): void {
  for (const type of ["pointerdown", "pointerup"]) {
    const event = new MouseEvent(type, { bubbles: true, button: 0, clientX: x, clientY: y });
    Object.defineProperty(event, "isPrimary", { value: true });
    map.canvas.dispatchEvent(event);
  }
}

describe.each([
  ["그리기", (engine: DrawEngine) => engine.draw("polygon")],
  ["편집", (engine: DrawEngine) => engine.edit(SQUARE)],
])("%s 도구의 선", (mode, begin) => {
  it("선 바로 밑에 저장한 뒤의 선택한 구역과 같은 흰 테두리를 둔다. 점은 그 위에 있다", () => {
    const { map, engine } = mount();

    begin(engine);

    expect(drawLayerIds(map)).toEqual([
      "chigis-draw-polygon",
      "chigis-draw-casing",
      "chigis-draw-polygon-outline",
      "chigis-draw-linestring",
      "chigis-draw-point",
      "chigis-draw-point-marker",
    ]);
    expect(map.getLayer("chigis-draw-casing")).toMatchObject({
      type: "line",
      source: "chigis-draw-polygon",
      layout: { "line-join": "round" },
      paint: { "line-color": "#ffffff", "line-width": savedWidth("chigis-zones-casing") },
    });
    // 모서리도 저장한 선처럼 둥글어야 끝냈을 때 모양이 튀지 않고, 뾰족한 모서리에서 테두리를 넘지 않는다.
    expect(map.getLayer("chigis-draw-polygon-outline")).toMatchObject({ layout: { "line-join": "round" } });
    engine.destroy();
  });

  it("선 굵기도 저장한 뒤의 선택한 구역과 같다", async () => {
    const { map, engine } = mount();
    begin(engine);
    if (mode === "그리기") {
      press(map, 10, 10);
      press(map, 110, 10);
      press(map, 110, 90);
    }

    expect(await drawnLineWidth(map)).toBe(savedWidth("chigis-zones-line"));
    engine.destroy();
  });

  it("치우면 레이어와 소스가 남지 않는다", () => {
    const { map, engine } = mount();
    begin(engine);

    // 가짜 지도는 쓰는 레이어가 남은 소스를 지우려 하면 던진다.
    engine.destroy();

    expect(drawLayerIds(map)).toEqual([]);
    expect(drawSourceIds(map)).toEqual([]);
  });
});

it("도구를 켠 뒤에 편집할 도형을 읽지 못해도, 치우면 남지 않는다", () => {
  const { map, engine } = mount();
  const [first, second] = SQUARE.coordinates[0]!;
  const broken = { type: "Polygon" as const, coordinates: [[first!, second!, first!]] };

  expect(() => engine.edit(broken)).toThrow("편집할 도형을 읽지 못했습니다.");
  engine.destroy();

  expect(drawLayerIds(map)).toEqual([]);
  expect(drawSourceIds(map)).toEqual([]);
});

describe("손가락으로 끝낸 누름", () => {
  /** 취소할 수 있는 touchend를 그림판에 보내고, 취소됐는지 돌려준다. */
  function touchend(map: AdapterMap): boolean {
    const event = new Event("touchend", { bubbles: true, cancelable: true });
    map.canvas.dispatchEvent(event);
    return event.defaultPrevented;
  }

  /** 실제처럼 그림판이 문서에 있어야 window가 다음 누름을 본다. */
  function drawing(): { map: AdapterMap; engine: DrawEngine } {
    events.onFinish.mockClear();
    const mounted = mount();
    document.body.appendChild(mounted.map.canvas);
    onTestFinished(() => mounted.map.canvas.remove());
    mounted.engine.draw("polygon");
    press(mounted.map, 10, 10);
    press(mounted.map, 110, 10);
    press(mounted.map, 110, 90);
    return mounted;
  }

  it("첫 점을 다시 눌러 끝낸 누름의 touchend는 한 번 취소한다. 도구를 바로 치워도 그렇다", async () => {
    const { map, engine } = drawing();
    press(map, 10, 10);
    // 끝났다는 알림은 마이크로태스크로 온다. 받는 쪽은 바로 도구를 치우고 패널을 연다.
    await Promise.resolve();
    expect(events.onFinish).toHaveBeenCalledTimes(1);
    engine.destroy();

    expect(touchend(map)).toBe(true);
    expect(touchend(map)).toBe(false);
  });

  it("점을 더하는 누름의 touchend는 취소하지 않는다", () => {
    const { map, engine } = drawing();

    expect(touchend(map)).toBe(false);
    press(map, 60, 120);
    expect(touchend(map)).toBe(false);
    expect(events.onFinish).not.toHaveBeenCalled();
    engine.destroy();
  });

  it("touchend가 없는 마우스로 끝낸 뒤, 다음 누름의 touchend는 취소하지 않는다", async () => {
    const { map, engine } = drawing();
    press(map, 10, 10);
    await Promise.resolve();
    expect(events.onFinish).toHaveBeenCalledTimes(1);
    engine.destroy();

    press(map, 200, 200);

    expect(touchend(map)).toBe(false);
  });
});

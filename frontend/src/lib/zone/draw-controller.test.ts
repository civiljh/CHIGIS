import type { Map as MapLibreMap } from "maplibre-gl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PolygonGeometry } from "@/lib/api";
import { DrawController, RESTORE_DELAY_MS, type DrawHost } from "@/lib/zone/draw-controller";
import type { DrawEngine, DrawEngineEvents, DrawEngineFactory } from "@/lib/zone/draw-engine";
import { drawSentence, initialDrawState, useDrawStore } from "@/lib/zone/draw-store";
import { rectangleAround } from "@/lib/zone/geometry";
import { useZoneStore } from "@/lib/zone/store";
import { OTHER_SQUARE, SQUARE, memoryStorage } from "@/lib/zone/testing";
import { FakeMap } from "@/test-utils/fake-maplibre";

/** 화면에 보이는 범위는 경도 129.0–129.5, 위도 35.6–36.0. 1°가 40,000px(300m 구역은 약 140px) */
class DrawMap extends FakeMap {
  zoomOnDoubleClick = true;
  dragPanEnabled = true;
  readonly dragPan = { enable: vi.fn(() => void (this.dragPanEnabled = true)) };
  readonly doubleClickZoom = {
    enable: vi.fn(() => void (this.zoomOnDoubleClick = true)),
    disable: vi.fn(() => void (this.zoomOnDoubleClick = false)),
  };
  getBounds() {
    return { contains: ([lng, lat]: [number, number]) => lng >= 129 && lng <= 129.5 && lat >= 35.6 && lat <= 36 };
  }
  project([lng, lat]: [number, number]) {
    return { x: (lng - 129) * 40_000, y: (36 - lat) * 40_000 };
  }
}

class FakeEngine implements DrawEngine {
  shape: PolygonGeometry | null = null;
  draft = false;
  destroyed = false;
  constructor(readonly events: DrawEngineEvents) {}
  readonly draw = vi.fn();
  readonly edit = vi.fn((geometry: PolygonGeometry) => void (this.shape = geometry));
  readonly current = () => this.shape;
  readonly hasDraft = () => this.draft;
  readonly reset = vi.fn(() => {
    this.shape = null;
    this.draft = false;
  });
  readonly setDeleting = vi.fn();
  readonly destroy = vi.fn(() => void (this.destroyed = true));
}

const engines: FakeEngine[] = [];
const factory: DrawEngineFactory = (_map, events) => {
  const engine = new FakeEngine(events);
  engines.push(engine);
  return engine;
};
const engine = () => engines.at(-1)!;

const asMap = (map: DrawMap) => map as unknown as MapLibreMap;
/** 저장한 알림의 종류를 지금 언어의 문장으로 만들어 본다. */
const draw = () => {
  const { session, problem, failure, announcement } = useDrawStore.getState();
  return {
    session,
    problem: problem && drawSentence(problem),
    failure: failure && drawSentence(failure),
    announcement: { id: announcement.id, text: drawSentence(announcement.note) },
  };
};
const zones = () => useZoneStore.getState().zones;

const host = {
  setCellSelectionEnabled: vi.fn(),
  showBounds: vi.fn(),
  onEnd: vi.fn(),
} satisfies DrawHost;

let map: DrawMap;
let controller: DrawController;

function make(load: () => Promise<DrawEngineFactory> = async () => factory): DrawController {
  const made = new DrawController(host, load);
  made.attach(asMap(map));
  return made;
}

const ring = (geometry: PolygonGeometry) => geometry.coordinates[0]!;
const polygon = (points: [number, number][]): PolygonGeometry => ({ type: "Polygon", coordinates: [[...points, points[0]!]] });
const BOWTIE = polygon([
  [129.2, 35.83],
  [129.21, 35.84],
  [129.21, 35.83],
  [129.2, 35.84],
]);
const selectionEnabled = () => host.setCellSelectionEnabled.mock.calls.at(-1)?.[0];

beforeEach(() => {
  vi.useFakeTimers();
  engines.length = 0;
  host.setCellSelectionEnabled.mockReset();
  host.showBounds.mockReset();
  host.onEnd.mockReset();
  useZoneStore.getState().reset();
  useZoneStore.getState().load(memoryStorage());
  useDrawStore.setState(initialDrawState());
  map = new DrawMap({});
  controller = make();
});

afterEach(() => {
  controller.dispose();
  vi.useRealTimers();
});

describe("새 구역 그리기", () => {
  it("시작하면 지도 누름이 격자를 고르지 않게 하고 고른 방식으로 그린다", async () => {
    const focus = vi.spyOn(map.canvas, "focus");

    await controller.start("polygon");

    expect(draw().session).toEqual({ type: "draw", shape: "polygon" });
    expect(selectionEnabled()).toBe(false);
    expect(engine().draw).toHaveBeenCalledExactlyOnceWith("polygon");
    expect(map.zoomOnDoubleClick).toBe(false);
    expect(focus).toHaveBeenCalled();
    expect(draw().announcement.text).toContain("지도를 눌러 꼭짓점을 찍으세요");
  });

  it("끝내면 구역을 만들고, 지도 누름은 잠깐 뒤에 되돌린다(마지막 누름이 격자를 고르지 않게)", async () => {
    await controller.start("polygon");
    const first = engine();

    first.events.onFinish(SQUARE);

    expect(zones().map((zone) => zone.geometry)).toEqual([SQUARE]);
    expect(useZoneStore.getState().selectedId).toBe(zones()[0]!.id);
    expect(draw().session).toBeNull();
    expect(draw().announcement.text).toBe("새 구역을 만들었습니다: 구역 1. 개발 조건을 넣고 분석해 주세요.");
    expect(host.onEnd).toHaveBeenCalledExactlyOnceWith("created");
    expect(first.destroyed).toBe(true);
    expect(map.dragPan.enable).toHaveBeenCalled();
    expect(selectionEnabled()).toBe(false);
    expect(map.zoomOnDoubleClick).toBe(false);

    vi.advanceTimersByTime(RESTORE_DELAY_MS);

    expect(selectionEnabled()).toBe(true);
    expect(map.zoomOnDoubleClick).toBe(true);
  });

  it("취소하면 아무것도 만들지 않는다", async () => {
    await controller.start("circle");

    controller.cancel();

    expect(zones()).toHaveLength(0);
    expect(draw().session).toBeNull();
    expect(draw().announcement.text).toBe("그리기를 취소했습니다.");
    expect(host.onEnd).toHaveBeenCalledExactlyOnceWith("cancelled");
  });

  it("다각형을 3개보다 적은 점으로 끝내려 하면 알리고 계속 그린다", async () => {
    await controller.start("polygon");

    controller.finish();

    expect(draw().problem).toBe("꼭짓점을 3개 이상 찍은 뒤에 눌러 주세요.");
    expect(draw().session).not.toBeNull();
    expect(zones()).toHaveLength(0);
  });

  it("끝내기 버튼은 지금까지 찍은 모양으로 만든다", async () => {
    await controller.start("polygon");
    engine().shape = OTHER_SQUARE;

    controller.finish();

    expect(zones().map((zone) => zone.geometry)).toEqual([OTHER_SQUARE]);
  });

  it.each([
    ["선이 만나는 모양", BOWTIE, "선이 서로 만나거나 닿아 구역을 만들지 않았습니다. 겹치지 않게 다시 그려 주세요."],
    ["너무 작은 모양", rectangleAround({ lon: 129.2, lat: 35.85 }, 5, 5), "구역이 너무 작습니다. 100㎡ 이상으로 다시 그려 주세요."],
    [
      "너무 넓은 모양",
      rectangleAround({ lon: 129.2, lat: 35.85 }, 10_000, 10_000),
      "구역이 너무 넓습니다(최대 100㎢). 지도를 확대한 뒤 다시 그려 주세요.",
    ],
  ])("%s은 만들지 않고 이유를 알린 뒤 다시 그리게 한다", async (_, geometry, reason) => {
    await controller.start("polygon");

    engine().events.onFinish(geometry);

    expect(zones()).toHaveLength(0);
    expect(engine().reset).toHaveBeenCalled();
    expect(draw().problem).toBe(reason);
    expect(draw().announcement.text).toBe(reason);
    expect(draw().session).toEqual({ type: "draw", shape: "polygon" });
  });

  it("자유형은 꼭짓점을 2,000개 이하로 줄여 만든다", async () => {
    const many = Array.from({ length: 5000 }, (_, index): [number, number] => {
      const angle = (2 * Math.PI * index) / 5000;
      return [129.2 + 0.011 * Math.cos(angle), 35.85 + 0.009 * Math.sin(angle)];
    });
    await controller.start("freehand");

    engine().events.onFinish(polygon(many));

    expect(zones()).toHaveLength(1);
    expect(ring(zones()[0]!.geometry).length - 1).toBeLessThanOrEqual(2000);
  });

  it("구역이 10개면 시작하지 않는다", async () => {
    for (let index = 0; index < 10; index += 1) useZoneStore.getState().addZone(SQUARE);

    await controller.start("polygon");

    expect(draw().session).toBeNull();
    expect(host.setCellSelectionEnabled).not.toHaveBeenCalled();
    expect(engines).toHaveLength(0);
  });

  it("도구를 불러오지 못하면 알리고 원래대로 돌린다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    controller.dispose();
    controller = make(() => Promise.reject(new Error("조각을 받지 못함")));

    await controller.start("polygon");

    expect(draw().session).toBeNull();
    expect(draw().failure).toBe("지도에서 그리기를 시작하지 못했습니다. 새로 고침한 뒤 다시 시도해 주세요.");
    expect(host.onEnd).toHaveBeenCalledExactlyOnceWith("failed");
    vi.advanceTimersByTime(RESTORE_DELAY_MS);
    expect(selectionEnabled()).toBe(true);
    controller.dismiss();
    expect(draw().failure).toBeNull();
  });

  it("도구를 불러오는 동안 취소하면 만들지 않는다", async () => {
    let resolve!: (value: DrawEngineFactory) => void;
    controller.dispose();
    controller = make(() => new Promise<DrawEngineFactory>((done) => (resolve = done)));

    const started = controller.start("polygon");
    controller.cancel();
    resolve(factory);
    await started;

    expect(engines).toHaveLength(0);
    expect(draw().session).toBeNull();
  });

  it("지도 구성요소의 오류 문장에 좌표가 있을 수 있어 그대로 남기지 않는다", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
    controller.dispose();
    controller = make(async () => () => {
      throw new Error("129.2, 35.8");
    });

    await controller.start("polygon");

    expect(draw().failure).not.toBeNull();
    expect(JSON.stringify(log.mock.calls)).not.toContain("129.2");
  });
});

describe("모양 고치기", () => {
  async function editFirst(geometry: PolygonGeometry = SQUARE): Promise<string> {
    const id = useZoneStore.getState().addZone(geometry)!;
    await controller.edit(id);
    return id;
  }

  it("그 구역의 모양으로 편집을 시작한다. 화면에 크게 보이면 지도를 옮기지 않는다", async () => {
    const id = await editFirst();

    expect(draw().session).toEqual({ type: "edit", zoneId: id, deleting: false });
    expect(engine().edit).toHaveBeenCalledExactlyOnceWith(SQUARE);
    expect(selectionEnabled()).toBe(false);
    expect(host.showBounds).not.toHaveBeenCalled();
  });

  it.each([
    ["화면 밖에 있으면", rectangleAround({ lon: 129.8, lat: 35.85 }, 300, 300)],
    ["화면에 너무 작게 보이면", rectangleAround({ lon: 129.2, lat: 35.85 }, 20, 20)],
  ])("%s 지도를 구역에 맞춘다", async (_, geometry) => {
    await editFirst(geometry);

    expect(host.showBounds).toHaveBeenCalledTimes(1);
  });

  it("구멍이 있는 구역은 편집을 시작하지 않는다(편집 도구가 구멍을 잃는다)", async () => {
    const holed: PolygonGeometry = {
      type: "Polygon",
      coordinates: [ring(SQUARE), ring(rectangleAround({ lon: 129.3015, lat: 35.901 }, 20, 20))],
    };

    await editFirst(holed);

    expect(draw().session).toBeNull();
    expect(engines).toHaveLength(0);
    expect(zones()[0]!.geometry).toEqual(holed);
    expect(host.setCellSelectionEnabled).not.toHaveBeenCalled();
    expect(host.onEnd).not.toHaveBeenCalled();
  });

  it("편집 완료를 누르면 바꾼 모양을 저장한다", async () => {
    const id = await editFirst();
    engine().shape = OTHER_SQUARE;

    controller.finish();

    expect(zones().find((zone) => zone.id === id)?.geometry).toEqual(OTHER_SQUARE);
    expect(draw().session).toBeNull();
    expect(draw().announcement.text).toBe("고친 모양을 저장했습니다.");
    expect(host.onEnd).toHaveBeenCalledExactlyOnceWith("saved");
  });

  it("바꾼 것이 없으면 그대로 두고 알린다", async () => {
    await editFirst();
    const before = zones();

    controller.finish();

    expect(zones()).toBe(before);
    expect(draw().announcement.text).toBe("모양은 바뀌지 않았습니다.");
    expect(host.onEnd).toHaveBeenCalledExactlyOnceWith("unchanged");
  });

  it("만들 수 없는 모양은 저장하지 않고 이유를 알리며 편집을 이어 간다", async () => {
    await editFirst();
    engine().shape = BOWTIE;

    controller.finish();

    expect(zones()[0]!.geometry).toEqual(SQUARE);
    expect(draw().problem).toBe("선이 서로 만나거나 닿아 저장할 수 없습니다. 꼭짓점을 옮기거나 ‘취소’를 누르세요.");
    expect(draw().session).not.toBeNull();
    engine().events.onChange();
    expect(draw().problem).toBeNull();
  });

  it("취소하면 바꾸기 전 모양이 남는다", async () => {
    await editFirst();
    engine().shape = OTHER_SQUARE;

    controller.cancel();

    expect(zones()[0]!.geometry).toEqual(SQUARE);
    expect(draw().announcement.text).toBe("편집을 취소했습니다. 모양은 바뀌지 않았습니다.");
  });

  it("꼭짓점 지우기를 켜고 끄며, 지울 수 없으면 알린다", async () => {
    const id = await editFirst();

    controller.setDeleting(true);

    expect(draw().session).toEqual({ type: "edit", zoneId: id, deleting: true });
    expect(engine().setDeleting).toHaveBeenLastCalledWith(true);
    expect(draw().announcement.text).toBe("지울 꼭짓점을 누르세요. 꼭짓점은 3개 이상 남아야 합니다.");
    engine().events.onNotice("keepThree");
    expect(draw().problem).toBe("꼭짓점은 3개 이상 남아야 합니다.");

    controller.setDeleting(false);

    expect(engine().setDeleting).toHaveBeenLastCalledWith(false);
    expect(draw().problem).toBeNull();
  });
});

describe("배경지도가 바뀔 때", () => {
  it("그리던 모양이 있었으면 새 스타일에서 다시 시작하고 알린다", async () => {
    await controller.start("polygon");
    const first = engine();
    first.draft = true;

    controller.release();
    expect(first.destroyed).toBe(true);
    controller.attach(asMap(map));
    await vi.waitFor(() => expect(engines).toHaveLength(2));

    expect(engine().draw).toHaveBeenCalledExactlyOnceWith("polygon");
    expect(draw().problem).toBe("배경지도가 바뀌어 그리던 모양이 지워졌습니다. 다시 그려 주세요.");
  });

  it("그리던 모양이 없으면 조용히 다시 시작한다", async () => {
    await controller.start("freehand");

    controller.release();
    controller.attach(asMap(map));
    await vi.waitFor(() => expect(engines).toHaveLength(2));

    expect(draw().problem).toBeNull();
  });

  it("고치던 모양은 그대로 이어 간다", async () => {
    const id = useZoneStore.getState().addZone(SQUARE)!;
    await controller.edit(id);
    engine().shape = OTHER_SQUARE;
    controller.setDeleting(true);

    controller.release();
    controller.attach(asMap(map));
    await vi.waitFor(() => expect(engines).toHaveLength(2));

    expect(engine().edit).toHaveBeenCalledExactlyOnceWith(OTHER_SQUARE);
    expect(engine().setDeleting).toHaveBeenLastCalledWith(true);
  });

  it("지도를 만들기 전에 시작하면 붙은 뒤에 그린다", async () => {
    controller.dispose();
    controller = new DrawController(host, async () => factory);

    await controller.start("polygon");
    expect(engines).toHaveLength(0);
    controller.attach(asMap(map));
    await vi.waitFor(() => expect(engines).toHaveLength(1));
  });
});

describe("화면에서 사라질 때", () => {
  it("그리던 것을 치우고 곧바로 원래대로 돌린다", async () => {
    await controller.start("polygon");
    const first = engine();

    controller.dispose();

    expect(first.destroyed).toBe(true);
    expect(draw().session).toBeNull();
    expect(selectionEnabled()).toBe(true);
    expect(map.zoomOnDoubleClick).toBe(true);
    expect(host.onEnd).not.toHaveBeenCalled();
  });

  it("끝낸 직후에 사라져도 지도 누름을 되돌린다", async () => {
    await controller.start("polygon");
    engine().events.onFinish(SQUARE);

    controller.dispose();

    expect(selectionEnabled()).toBe(true);
    expect(map.zoomOnDoubleClick).toBe(true);
  });
});

describe("다른 화면에 다녀올 때", () => {
  /** 화면을 떠났다가(park) 새 화면의 도구가 이어받는다(resume). 지도는 그 뒤에 붙는다. */
  async function leaveAndReturn(): Promise<void> {
    controller.park();
    expect(draw().session).toBeNull();
    expect(selectionEnabled()).toBe(true);
    map = new DrawMap({});
    controller = new DrawController(host, async () => factory);
    controller.resume();
    controller.attach(asMap(map));
    await vi.waitFor(() => expect(useDrawStore.getState().parked).toBeNull());
    await Promise.resolve();
  }

  it("고치던 모양과 꼭짓점 지우기를 이어 간다", async () => {
    const id = useZoneStore.getState().addZone(SQUARE)!;
    await controller.edit(id);
    engine().shape = OTHER_SQUARE;
    controller.setDeleting(true);

    await leaveAndReturn();

    expect(engines).toHaveLength(2);
    expect(engines[0]!.destroyed).toBe(true);
    expect(draw().session).toEqual({ type: "edit", zoneId: id, deleting: true });
    expect(engine().edit).toHaveBeenCalledExactlyOnceWith(OTHER_SQUARE);
    expect(engine().setDeleting).toHaveBeenCalledWith(true);
    expect(selectionEnabled()).toBe(false);
    // 저장은 편집을 끝낼 때 한다.
    expect(zones()[0]!.geometry).toEqual(SQUARE);
    controller.finish();
    expect(zones()[0]!.geometry).toEqual(OTHER_SQUARE);
  });

  it("찍던 점은 이어 갈 수 없어 같은 도구로 다시 시작하고 알린다", async () => {
    await controller.start("polygon");
    engine().draft = true;

    await leaveAndReturn();

    expect(draw().session).toEqual({ type: "draw", shape: "polygon" });
    expect(engine().draw).toHaveBeenCalledExactlyOnceWith("polygon");
    expect(draw().problem).toBe("다른 화면에 다녀오면서 그리던 점이 지워졌습니다. 다시 그려 주세요.");
  });

  it("찍은 점이 없었으면 알릴 것이 없다", async () => {
    await controller.start("circle");

    await leaveAndReturn();

    expect(draw().session).toEqual({ type: "draw", shape: "circle" });
    expect(draw().problem).toBeNull();
  });

  it("그리지 않고 있었으면 맡길 것이 없다", () => {
    controller.park();
    controller.resume();

    expect(useDrawStore.getState().parked).toBeNull();
    expect(draw().session).toBeNull();
    expect(host.setCellSelectionEnabled).not.toHaveBeenCalled();
  });
});

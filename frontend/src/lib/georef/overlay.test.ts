import type { Map as MapLibreMap } from "maplibre-gl";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FakeMap } from "@/test-utils/fake-maplibre";
import { editReducer, NO_EDITS } from "./edit";
import { mapData, type MapData } from "./map-data";
import { MARKER_KINDS, markerImageId } from "./markers";
import { GeorefOverlay, LAYER_IDS, LAYERS, sourceId } from "./overlay";
import { makeGeorefResult, SHEET_IDS } from "./testing";

/** 화면 좌표: 가운데(129.2, 35.9)가 (400, 300)이고 0.001°가 1px */
class ProjectingMap extends FakeMap {
  override center = { lng: 129.2, lat: 35.9 };
  project([lng, lat]: [number, number]): { x: number; y: number } {
    return { x: 400 + (lng - this.center.lng) * 1000, y: 300 - (lat - this.center.lat) * 1000 };
  }
}

const result = makeGeorefResult();
const SHEET = SHEET_IDS[0];
const edit = editReducer(NO_EDITS, { type: "open", sheet: SHEET, points: result.points })[SHEET]!;
const data: MapData = mapData({
  result,
  view: "now",
  show: { arrows: true, errorMap: true, summits: true },
  edit: { sheet: edit, selected: null, fit: null, adding: null },
  picked: null,
});

let canDrag = true;
const onMoved = vi.fn();
let map: ProjectingMap;
let overlay: GeorefOverlay;

const feature = (layer: string, properties: Record<string, unknown>, coordinates: [number, number]) => ({
  layer: { id: layer },
  properties,
  geometry: { type: "Point", coordinates },
});
/** 점 하나가 (129.1, 35.92), 곧 (300, 280)에 있다. */
const POINT = feature(LAYER_IDS.points, { key: "1-01-01" }, [129.1, 35.92]);

/** 가짜 지도는 층을 걸러 주지 않으므로 여기서 거른다. */
function render(features: ReturnType<typeof feature>[]): void {
  map.queryRenderedFeatures.mockImplementation((_, options) => {
    const layers = (options as { layers: string[] }).layers;
    return features.filter((item) => layers.includes(item.layer.id));
  });
}

const pointer = (x: number, y: number, extra: Record<string, unknown> = {}) => ({
  point: { x, y },
  lngLat: { lng: map.center.lng + (x - 400) / 1000, lat: map.center.lat - (y - 300) / 1000 },
  originalEvent: { button: 0 },
  preventDefault: vi.fn(),
  ...extra,
});

beforeEach(() => {
  FakeMap.reset();
  canDrag = true;
  onMoved.mockReset();
  map = new ProjectingMap({ style: {} });
  overlay = new GeorefOverlay(data, { canDrag: () => canDrag, onMoved });
  overlay.attach(map as unknown as MapLibreMap, undefined);
});

describe("지도에 넣기", () => {
  it("그림과 소스를 넣고 층을 언제나 같은 차례로 올린다", () => {
    expect([...map.images.keys()]).toEqual(MARKER_KINDS.map(markerImageId));
    expect(map.layers.map((layer) => layer.id)).toEqual(LAYERS.map((layer) => layer.id));
    expect(map.getSource(sourceId("points"))!.data).toEqual(data.points);
    // 글꼴이 없는 바탕에서도 그려지도록 글자 층은 쓰지 않는다.
    for (const layer of map.layers) expect(layer.layout?.["text-field"]).toBeUndefined();
  });

  it("자료를 바꾸면 소스만 바꾸고, 떼면 층과 소스를 모두 지운다", () => {
    const next = { ...data, points: { ...data.points, features: [] } };
    overlay.setData(next);
    expect(map.getSource(sourceId("points"))!.data).toEqual(next.points);
    overlay.detach(map as unknown as MapLibreMap);
    expect(map.layers).toEqual([]);
    expect(map.sources.size).toBe(0);
    expect(map.listenerCount("mousedown")).toBe(0);
  });

  it("뗀 뒤(release)에는 자료를 보관만 하고, 다시 붙이면 그 자료로 그린다", () => {
    overlay.release();
    const next = { ...data, arrows: { ...data.arrows, features: [] } };
    overlay.setData(next);
    const again = new ProjectingMap({ style: {} });
    overlay.attach(again as unknown as MapLibreMap, undefined);
    expect(again.getSource(sourceId("arrows"))!.data).toEqual(next.arrows);
  });
});

describe("누른 자리", () => {
  it("확인 지점, 기준점, 칸의 차례로 찾는다", () => {
    const summit = feature(LAYER_IDS.summitsClear, { index: 2 }, [129.1001, 35.92]);
    const cell = feature(LAYER_IDS.cells, { index: 3 }, [129.1, 35.92]);
    render([summit, POINT, cell]);
    expect(overlay.hitAt([129.1, 35.92])).toEqual({ kind: "summit", index: 2, position: [129.1001, 35.92] });
    expect(overlay.pointAt([129.1, 35.92])).toBe("1-01-01");
    render([POINT, cell]);
    expect(overlay.hitAt([129.1, 35.92])).toEqual({ kind: "point", key: "1-01-01", position: [129.1, 35.92] });
    render([cell]);
    expect(overlay.hitAt([129.1, 35.92])).toEqual({ kind: "cell", index: 3 });
    render([]);
    expect(overlay.hitAt([129.1, 35.92])).toBeNull();
    expect(overlay.pointAt([129.1, 35.92])).toBeNull();
  });

  it("가까운 점이 여럿이면 가장 가까운 것", () => {
    const near = feature(LAYER_IDS.points, { key: "가까움" }, [129.101, 35.92]);
    const far = feature(LAYER_IDS.points, { key: "멂" }, [129.104, 35.92]);
    render([far, near]);
    expect(overlay.pointAt([129.1, 35.92])).toBe("가까움");
  });
});

describe("끌어 옮기기", () => {
  beforeEach(() => render([POINT]));

  it("점에서 눌러 끌면 지도를 움직이지 않고, 놓을 때 한 번 알린다", () => {
    const down = pointer(300, 280);
    map.emit("mousedown", down);
    expect(down.preventDefault).toHaveBeenCalled();
    map.emit("mousemove", pointer(340, 280));
    expect(onMoved).not.toHaveBeenCalled();
    const preview = map.getSource(sourceId("points"))!.data as MapData["points"];
    expect(preview.features.find((item) => item.properties["key"] === "1-01-01")!.geometry).toEqual({
      type: "Point",
      coordinates: [129.14, 35.92],
    });
    window.dispatchEvent(new MouseEvent("mouseup"));
    expect(onMoved).toHaveBeenCalledOnce();
    expect(onMoved.mock.calls[0]![0]).toBe("1-01-01");
    expect(onMoved.mock.calls[0]![1][0]).toBeCloseTo(129.14, 6);
    window.dispatchEvent(new MouseEvent("mouseup"));
    expect(onMoved).toHaveBeenCalledOnce();
  });

  it("조금만 움직인 것은 누른 것으로 보고 옮기지 않는다", () => {
    map.emit("mousedown", pointer(300, 280));
    map.emit("mousemove", pointer(301, 281));
    window.dispatchEvent(new MouseEvent("mouseup"));
    expect(onMoved).not.toHaveBeenCalled();
  });

  it("끌 수 없거나 왼쪽 단추가 아니면 지도에 맡긴다", () => {
    canDrag = false;
    const down = pointer(300, 280);
    map.emit("mousedown", down);
    expect(down.preventDefault).not.toHaveBeenCalled();
    canDrag = true;
    const right = pointer(300, 280, { originalEvent: { button: 2 } });
    map.emit("mousedown", right);
    expect(right.preventDefault).not.toHaveBeenCalled();
  });

  it("손가락 하나로 끌어 옮긴다. 두 손가락이면 그만둔다", () => {
    const touch = (x: number, y: number, count = 1) => pointer(x, y, { points: new Array(count).fill({ x, y }) });
    map.emit("touchstart", touch(300, 280));
    map.emit("touchmove", touch(330, 280));
    map.emit("touchend", touch(330, 280));
    expect(onMoved).toHaveBeenCalledOnce();

    onMoved.mockReset();
    map.emit("touchstart", touch(300, 280));
    map.emit("touchmove", touch(330, 280));
    map.emit("touchmove", touch(340, 280, 2));
    map.emit("touchend", touch(340, 280));
    expect(onMoved).not.toHaveBeenCalled();
    // 그만두면 그림을 되돌린다.
    expect(map.getSource(sourceId("points"))!.data).toEqual(data.points);
  });

  it("점 위에서는 옮길 수 있다는 커서를 보인다", () => {
    map.emit("mousemove", pointer(300, 280));
    expect(map.getCanvas().style.cursor).toBe("move");
    render([]);
    map.emit("mousemove", pointer(100, 100));
    expect(map.getCanvas().style.cursor).toBe("");
  });
});

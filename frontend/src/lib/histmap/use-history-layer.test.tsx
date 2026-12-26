import type { Map as MapLibreMap } from "maplibre-gl";
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { mapOverlays } from "@/lib/map/overlays";
import { FakeMap } from "@/test-utils/fake-maplibre";
import { HISTORY_ID } from "./layer";
import { initialHistoryState, useHistoryStore } from "./store";
import { makeHistoryMap } from "./testing";
import { useHistoryLayer } from "./use-history-layer";

let fake: FakeMap;
const map = () => fake as unknown as MapLibreMap;
const ANCHORS = { backdrop: "backdrop", base: "base", top: undefined };
const layerIds = () => fake.layers.map((layer) => layer.id);
const opacity = () => fake.getLayer(HISTORY_ID)?.paint?.["raster-opacity"];
const ready = () => act(() => useHistoryStore.setState({ load: { status: "ready", map: makeHistoryMap() } }));
const show = (shown: boolean) => act(() => useHistoryStore.getState().setShown(shown));

function newStyle(): void {
  fake = new FakeMap({ style: { version: 8, sources: {}, layers: [] } });
  fake.addLayer({ id: "backdrop", type: "background" });
  fake.addLayer({ id: "base", type: "background" });
}

beforeEach(() => {
  useHistoryStore.setState(initialHistoryState);
  newStyle();
  mapOverlays.styleReady(map(), ANCHORS);
});

afterEach(() => {
  mapOverlays.mapRemoved(map());
});

describe("useHistoryLayer", () => {
  it("지도 정보를 받고 켰을 때만 넣는다. 처음 불투명도는 70%다", () => {
    renderHook(() => useHistoryLayer());
    show(true);
    expect(layerIds()).toEqual(["backdrop", "base"]);
    show(false);
    ready();
    expect(layerIds()).toEqual(["backdrop", "base"]);

    show(true);
    expect(layerIds()).toEqual([HISTORY_ID, "backdrop", "base"]);
    expect(opacity()).toBe(0.7);

    act(() => useHistoryStore.getState().setOpacity(0.3));
    expect(opacity()).toBe(0.3);

    show(false);
    expect(layerIds()).toEqual(["backdrop", "base"]);
    expect(fake.getSource(HISTORY_ID)).toBeUndefined();
  });

  it("다시 받기를 누르면 소스를 새로 넣고 실패 알림을 지운다", () => {
    ready();
    show(true);
    renderHook(() => useHistoryLayer());
    const source = fake.getSource(HISTORY_ID);
    act(() => fake.emit("error", { error: new Error("tile"), sourceId: HISTORY_ID }));
    expect(useHistoryStore.getState().tileFailed).toBe(true);

    act(() => useHistoryStore.getState().retryTiles());

    expect(useHistoryStore.getState().tileFailed).toBe(false);
    expect(fake.getSource(HISTORY_ID)).not.toBe(source);
    expect(layerIds()).toEqual([HISTORY_ID, "backdrop", "base"]);
    expect(fake.listenerCount("error")).toBe(1);
  });

  it("타일이 같은 새 정보를 받으면(언어를 바꿔 다시 받음) 소스를 그대로 두고 출처 표기만 고친다", () => {
    ready();
    show(true);
    renderHook(() => useHistoryLayer());
    const source = fake.getSource(HISTORY_ID);
    const changed: unknown[] = [];
    fake.on("styledata", (event) => changed.push(event));

    act(() =>
      useHistoryStore.setState({ load: { status: "ready", map: makeHistoryMap({ attribution: ["Test library"] }) } }),
    );

    expect(fake.getSource(HISTORY_ID)).toBe(source);
    expect((source as unknown as { attribution?: string }).attribution).toBe("Test library");
    expect(changed).toHaveLength(1);
  });

  it("배경지도를 바꾸면 켠 채로 다시 붙는다", () => {
    ready();
    show(true);
    renderHook(() => useHistoryLayer());

    act(() => mapOverlays.styleCleared());
    newStyle();
    act(() => mapOverlays.styleReady(map(), ANCHORS));

    expect(layerIds()).toEqual([HISTORY_ID, "backdrop", "base"]);
  });

  it("화면이 사라지면 지도에서 지운다", () => {
    ready();
    show(true);
    const { unmount } = renderHook(() => useHistoryLayer());

    unmount();

    expect(layerIds()).toEqual(["backdrop", "base"]);
    show(false);
    show(true);
    expect(layerIds()).toEqual(["backdrop", "base"]);
  });
});

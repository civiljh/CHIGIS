import type { Map as MapLibreMap } from "maplibre-gl";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  OverlayRegistry,
  mapOverlays,
  registerBackdropOverlay,
  registerBaseOverlay,
  registerMapOverlay,
  type MapOverlay,
} from "@/lib/map/overlays";

const map = { name: "지도" } as unknown as MapLibreMap;
const other = { name: "다른 지도" } as unknown as MapLibreMap;

function fakeOverlay(calls: string[] = [], name = "가"): MapOverlay & { attach: ReturnType<typeof vi.fn>; detach: ReturnType<typeof vi.fn> } {
  return {
    attach: vi.fn((_map: MapLibreMap, beforeId: string | undefined) => calls.push(`${name}:${beforeId ?? "-"}`)),
    detach: vi.fn(() => calls.push(`${name}:detach`)),
  };
}

const ANCHORS = { backdrop: "backdrop-anchor", base: "anchor", top: "label" };

afterEach(() => {
  vi.restoreAllMocks();
});

describe("OverlayRegistry", () => {
  it("지도가 준비되기 전에 등록하면 준비된 뒤에 attach를 부른다", () => {
    const registry = new OverlayRegistry();
    const overlay = fakeOverlay();
    registry.register(overlay);
    expect(overlay.attach).not.toHaveBeenCalled();

    registry.mapCreated(map);
    expect(overlay.attach).not.toHaveBeenCalled();

    registry.styleReady(map, ANCHORS);
    expect(overlay.attach).toHaveBeenCalledExactlyOnceWith(map, "label");
  });

  it("지도가 이미 준비됐으면 등록하자마자 attach를 부른다", () => {
    const registry = new OverlayRegistry();
    registry.styleReady(map, ANCHORS);
    const overlay = fakeOverlay();
    registry.register(overlay);
    expect(overlay.attach).toHaveBeenCalledExactlyOnceWith(map, "label");
  });

  it("스타일이 바뀔 때마다 다시 attach를 부른다. 바뀌는 중에 등록한 것은 새 스타일이 준비될 때 넣는다", () => {
    const registry = new OverlayRegistry();
    registry.styleReady(map, ANCHORS);
    const first = fakeOverlay();
    registry.register(first);

    registry.styleCleared();
    const second = fakeOverlay();
    registry.register(second);
    expect(second.attach).not.toHaveBeenCalled();

    registry.styleReady(map, { backdrop: "backdrop-anchor", base: "anchor", top: undefined });
    expect(first.attach).toHaveBeenCalledTimes(2);
    expect(first.attach).toHaveBeenLastCalledWith(map, undefined);
    expect(second.attach).toHaveBeenCalledExactlyOnceWith(map, undefined);
  });

  it("뒤에 까는 것, 바탕 그림, 그 위의 그림 순서로 넣는다. 등록 순서와 상관없다", () => {
    const calls: string[] = [];
    const registry = new OverlayRegistry();
    registry.register(fakeOverlay(calls, "위1"), "top");
    registry.register(fakeOverlay(calls, "바탕"), "base");
    registry.register(fakeOverlay(calls, "뒤"), "backdrop");
    registry.register(fakeOverlay(calls, "위2"), "top");
    registry.styleReady(map, ANCHORS);
    expect(calls).toEqual(["뒤:backdrop-anchor", "바탕:anchor", "위1:label", "위2:label"]);
  });

  it("등록을 풀면 detach를 한 번만 부르고, 그 뒤에는 attach하지 않는다", () => {
    const registry = new OverlayRegistry();
    registry.styleReady(map, ANCHORS);
    const overlay = fakeOverlay();
    const unregister = registry.register(overlay);

    unregister();
    unregister();
    registry.styleCleared();
    registry.styleReady(map, ANCHORS);

    expect(overlay.detach).toHaveBeenCalledExactlyOnceWith(map);
    expect(overlay.attach).toHaveBeenCalledOnce();
  });

  it("배경지도를 바꾸는 중에 등록을 풀어도 detach를 부른다(지도는 남아 있다)", () => {
    const registry = new OverlayRegistry();
    registry.styleReady(map, ANCHORS);
    const overlay = fakeOverlay();
    const unregister = registry.register(overlay);
    registry.styleCleared();

    unregister();
    expect(overlay.detach).toHaveBeenCalledExactlyOnceWith(map);
  });

  it("지도가 사라졌으면 detach를 부르지 않고, 새 지도가 준비되면 남은 그림을 다시 넣는다", () => {
    const registry = new OverlayRegistry();
    registry.styleReady(map, ANCHORS);
    const kept = fakeOverlay();
    const removed = fakeOverlay();
    registry.register(kept);
    const unregister = registry.register(removed);

    registry.mapRemoved(map);
    unregister();
    expect(removed.detach).not.toHaveBeenCalled();

    registry.styleReady(other, ANCHORS);
    expect(kept.attach).toHaveBeenLastCalledWith(other, "label");
    expect(removed.attach).toHaveBeenCalledOnce();
  });

  it("내부용 release가 있으면 스타일이 바뀌기 직전과 지도가 사라질 때 부른다", () => {
    const registry = new OverlayRegistry();
    registry.styleReady(map, ANCHORS);
    const release = vi.fn();
    const overlay = { ...fakeOverlay(), release };
    registry.register(overlay);

    registry.styleCleared();
    expect(release).toHaveBeenCalledOnce();
    registry.styleReady(map, ANCHORS);
    registry.mapRemoved(map);
    expect(release).toHaveBeenCalledTimes(2);
  });

  it("지나간 지도를 없애라는 알림은 지금 지도에 영향을 주지 않는다", () => {
    const registry = new OverlayRegistry();
    registry.styleReady(other, ANCHORS);
    registry.mapRemoved(map);
    const overlay = fakeOverlay();
    registry.register(overlay);
    expect(overlay.attach).toHaveBeenCalledExactlyOnceWith(other, "label");
  });

  it("한 그림이 넣기에 실패해도 다음 그림은 넣고, 실패는 콘솔에 남긴다", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const registry = new OverlayRegistry();
    const broken: MapOverlay = {
      attach: () => {
        throw new Error("넣기 실패");
      },
      detach: () => undefined,
    };
    const overlay = fakeOverlay();
    registry.register(broken);
    registry.register(overlay);
    registry.styleReady(map, ANCHORS);
    expect(overlay.attach).toHaveBeenCalledOnce();
    expect(error).toHaveBeenCalledOnce();
  });
});

describe("registerMapOverlay", () => {
  it("화면 전체가 함께 쓰는 목록에 더하고, 바탕 그림보다 위(지명 아래)에 넣게 한다", () => {
    const calls: string[] = [];
    const unregisterTop = registerMapOverlay(fakeOverlay(calls, "위"));
    const unregisterBase = registerBaseOverlay(fakeOverlay(calls, "바탕"));
    const unregisterBackdrop = registerBackdropOverlay(fakeOverlay(calls, "뒤"));
    mapOverlays.styleReady(map, ANCHORS);
    expect(calls).toEqual(["뒤:backdrop-anchor", "바탕:anchor", "위:label"]);
    unregisterTop();
    unregisterBase();
    unregisterBackdrop();
    mapOverlays.mapRemoved(map);
  });
});

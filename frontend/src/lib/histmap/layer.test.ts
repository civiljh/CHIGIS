import type { Map as MapLibreMap } from "maplibre-gl";
import { describe, expect, it, vi } from "vitest";
import { FakeMap } from "@/test-utils/fake-maplibre";
import { HISTORY_ID, HistoryLayer, historySource } from "./layer";
import { makeHistoryMap } from "./testing";

function fakeMap(): { fake: FakeMap; map: MapLibreMap } {
  const fake = new FakeMap({ style: { version: 8, sources: {}, layers: [] } });
  fake.addLayer({ id: "anchor", type: "background" });
  return { fake, map: fake as unknown as MapLibreMap };
}

const layerIds = (map: FakeMap) => map.layers.map((layer) => layer.id);

describe("historySource", () => {
  it("응답의 타일 크기, 줌, 범위를 쓰고 출처 표기는 HTML로 읽히지 않게 한다", () => {
    expect(historySource(makeHistoryMap(), "http://app.test")).toEqual({
      type: "raster",
      url: "pmtiles://http://app.test/tiles/history.pmtiles?v=0123456789ab",
      tileSize: 512,
      minzoom: 9,
      maxzoom: 14,
      bounds: [129.0, 35.67, 129.51, 36.0],
      attribution: "시험 도서관 &lt;원자료&gt;",
    });
  });
});

describe("HistoryLayer", () => {
  it("타일 정보와 출처만 있어도 그린다(위치 맞춤 시험판 타일)", () => {
    const { fake, map } = fakeMap();
    const picture = {
      tiles: { url: "/tiles/georef.pmtiles?v=abc", min_zoom: 9, max_zoom: 14, tile_size: 512, bounds: [129, 35.6, 129.5, 36] as const },
      attribution: ["시험"],
    };
    new HistoryLayer(picture, 0.5, vi.fn()).attach(map, "anchor");
    expect(fake.getSource(HISTORY_ID)?.spec["url"]).toMatch(/\/tiles\/georef\.pmtiles\?v=abc$/);
  });

  it("붙으면 래스터 레이어를 기준 레이어 아래에 넣고, 불투명도를 바꾼다", () => {
    const { fake, map } = fakeMap();
    const onTileError = vi.fn();
    const layer = new HistoryLayer(makeHistoryMap(), 0.7, onTileError);

    layer.attach(map, "anchor");
    expect(layerIds(fake)).toEqual([HISTORY_ID, "anchor"]);
    expect(fake.getSource(HISTORY_ID)?.spec).toMatchObject({ type: "raster", tileSize: 512, maxzoom: 14 });
    expect(fake.getLayer(HISTORY_ID)).toMatchObject({ type: "raster", source: HISTORY_ID, paint: { "raster-opacity": 0.7 } });
    expect(onTileError).toHaveBeenCalledExactlyOnceWith(false);

    layer.setOpacity(0.25);
    expect(fake.getLayer(HISTORY_ID)?.paint).toEqual({ "raster-opacity": 0.25 });
  });

  it("자기 소스의 오류만 타일 실패로 알린다", () => {
    const { fake, map } = fakeMap();
    const onTileError = vi.fn();
    const layer = new HistoryLayer(makeHistoryMap(), 0.7, onTileError);
    layer.attach(map, "anchor");
    onTileError.mockClear();

    fake.emit("error", { error: new Error("tile"), sourceId: "chigis-grid" });
    fake.emit("error", { error: new Error("font") });
    expect(onTileError).not.toHaveBeenCalled();
    fake.emit("error", { error: new Error("tile"), sourceId: HISTORY_ID });
    expect(onTileError).toHaveBeenCalledExactlyOnceWith(true);
  });

  it("스타일이 바뀌면 release 뒤 다시 붙고, 그동안 바꾼 불투명도를 쓴다", () => {
    const first = fakeMap();
    const layer = new HistoryLayer(makeHistoryMap(), 0.7, vi.fn());
    layer.attach(first.map, "anchor");

    layer.release();
    expect(first.fake.listenerCount("error")).toBe(0);
    layer.setOpacity(0.4);
    expect(first.fake.getLayer(HISTORY_ID)?.paint).toEqual({ "raster-opacity": 0.7 });

    const next = fakeMap();
    layer.attach(next.map, "anchor");
    expect(next.fake.getLayer(HISTORY_ID)?.paint).toEqual({ "raster-opacity": 0.4 });
  });

  it("떼면 레이어와 소스를 지우고 오류를 더 듣지 않는다. 이미 지워졌어도 괜찮다", () => {
    const { fake, map } = fakeMap();
    const layer = new HistoryLayer(makeHistoryMap(), 0.7, vi.fn());
    layer.attach(map, "anchor");

    layer.detach(map);
    expect(layerIds(fake)).toEqual(["anchor"]);
    expect(fake.getSource(HISTORY_ID)).toBeUndefined();
    expect(fake.listenerCount("error")).toBe(0);

    expect(() => layer.detach(map)).not.toThrow();
  });
});

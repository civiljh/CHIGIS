import { describe, expect, it, vi } from "vitest";
import { setLanguage } from "@/lib/i18n/language";
import { FakeMap } from "@/test-utils/fake-maplibre";
import { CHANGE_COLORS, CLASS_COLORS, COVER_COLORS } from "./colors";
import { cellAt } from "./grid";
import { exactShare, wholeShare } from "./format";
import { fillColor, LAYER_IDS, OldmapOverlay, SOURCE_IDS, underLinesId, type OldmapView } from "./overlay";
import { HATCH_ID, lowHatch } from "./patterns";
import { symbolImage, symbolImageId } from "./symbols";
import { makeOldmapResult } from "./testing";

const result = makeOldmapResult();
const view = (change: Partial<OldmapView> = {}): OldmapView => ({ result, mode: "old", symbols: false, picked: null, ...change });

/** `["match", ["get", key], 값, 색, …, 기본색]`의 값과 색 */
function pairs(expression: unknown): Record<number, string> {
  const items = (expression as unknown[]).slice(2, -1);
  return Object.fromEntries(items.flatMap((item, at) => (at % 2 === 0 ? [[item as number, items[at + 1] as string]] : [])));
}

describe("색과 이름의 짝", () => {
  it("지시서의 표와 같다", () => {
    expect(CLASS_COLORS).toEqual({
      paddy: "#d9ac55",
      dry: "#6f9d00",
      village: "#d5419a",
      forest: "#007554",
      waste: "#a94300",
      sand: "#4f8cec",
    });
    expect(COVER_COLORS).toEqual({ forest: "#007554", cropland: "#d9ac55", built: "#d5419a", water: "#4f8cec", other: "#a94300" });
    expect(CHANGE_COLORS).toEqual({ 0: "#c3ccd0", 1: "#007554", 2: "#d5419a", 3: "#d9ac55", 4: "#a94300" });
  });

  it("타일의 번호를 문서의 차례로 읽어 ID의 색을 고른다", () => {
    expect(pairs(fillColor(result, "old"))).toEqual({ 0: "#d9ac55", 1: "#6f9d00", 2: "#d5419a", 3: "#007554", 4: "#a94300", 5: "#4f8cec" });
    expect(pairs(fillColor(result, "now"))).toEqual({ 0: "#007554", 1: "#d9ac55", 2: "#d5419a", 3: "#4f8cec", 4: "#a94300" });
    const reversed = { ...result, classes: [...result.classes].reverse() };
    expect(pairs(fillColor(reversed, "old"))[0]).toBe("#4f8cec");
  });

  it("변화에서 `c`가 없는 칸은 칠하지 않는다('그대로'가 아니다)", () => {
    const [kind, has, change, otherwise] = fillColor(result, "change") as unknown as unknown[];
    expect([kind, has, otherwise]).toEqual(["case", ["has", "c"], "rgba(0, 0, 0, 0)"]);
    expect(pairs(change)).toEqual({ 0: "#c3ccd0", 1: "#007554", 2: "#d5419a", 3: "#d9ac55", 4: "#a94300" });
  });
});

describe("비율의 표기", () => {
  it("시험의 비율은 서버의 값 그대로, 범위는 소수 한 자리", () => {
    expect(exactShare([87.9, 83.5, 91.3])).toEqual({ value: "87.9%", range: "83.5–91.3" });
    expect(exactShare([57, 45, 100])).toEqual({ value: "57.0%", range: "45.0–100.0" });
  });

  it("시 전체의 비율은 칸 수에서 구해 두 번 반올림하지 않는다", () => {
    // 194/457 = 42.45%. 서버의 42.5를 다시 반올림하면 43%가 된다.
    expect(wholeShare(194, 457, [42.5, 38.7, 46.3])).toEqual({ value: "42%", range: "39–46" });
    expect(() => wholeShare(1, 0, [0, 0, 0])).toThrow(RangeError);
  });
});

describe("빗금과 기호 그림", () => {
  it("빗금은 투명한 바탕의 흰 선이다", () => {
    const { data, width, height } = lowHatch();
    const alphas = new Set<number>();
    for (let at = 0; at < width * height; at += 1) {
      const alpha = data[at * 4 + 3]!;
      alphas.add(alpha);
      if (alpha > 0) expect([...data.slice(at * 4, at * 4 + 3)]).toEqual([255, 255, 255]);
    }
    expect([...alphas].sort((a, b) => a - b)).toEqual([0, 255]);
  });

  it("기호마다 모양이 다르고 흰 테두리가 있다", () => {
    const images = (["paddy", "waste", "pine", "conifer"] as const).map((id) => symbolImage(id));
    expect(new Set(images.map((image) => image.data.join(","))).size).toBe(4);
    for (const { data } of images) {
      const colors = new Set<string>();
      for (let at = 0; at < data.length; at += 4) if (data[at + 3] === 255) colors.add(`${data[at]},${data[at + 1]}`);
      expect(colors).toContain("255,255");
      expect(colors).toContain("27,38");
    }
  });
});

describe("배경지도의 선 아래 자리", () => {
  const layers = (...items: [string, string][]) => items.map(([id, type]) => ({ id, type }));

  it("마지막 면 바로 위: 그 위의 선과 글자는 칸 위에 그린다", () => {
    const style = layers(["bg", "background"], ["water", "fill"], ["river", "line"], ["building", "fill"], ["road", "line"], ["label", "symbol"]);
    expect(underLinesId(style, "label")).toBe("road");
  });

  it("이 화면이 넣은 레이어는 세지 않고, 위에 아무것도 없으면 받은 자리를 쓴다", () => {
    expect(underLinesId(layers(["bg", "background"], ["chigis-anchor", "background"]), undefined)).toBe("chigis-anchor");
    expect(underLinesId(layers(["bg", "background"]), "x")).toBe("x");
  });
});

const BASE_STYLE = {
  sources: {},
  layers: [
    { id: "bg", type: "background" },
    { id: "road", type: "line" },
    { id: "label", type: "symbol" },
  ],
};

class ProjectingMap extends FakeMap {
  readonly setMinZoom = vi.fn();

  project([x, y]: [number, number]): { x: number; y: number } {
    return { x, y };
  }
}

function attached(change: Partial<OldmapView> = {}) {
  const map = new ProjectingMap({ style: structuredClone(BASE_STYLE) });
  const onTileError = vi.fn();
  const overlay = new OldmapOverlay(view(change), onTileError);
  overlay.attach(map as never, "label");
  return { map, overlay, onTileError };
}

const ids = (map: FakeMap) => map.getStyle().layers.map((layer) => layer.id);

describe("지도 그림", () => {
  it("칸과 빗금은 도로 아래, 점과 테두리는 지명 바로 아래에 넣는다", () => {
    const { map } = attached();
    expect(ids(map)).toEqual([
      "bg",
      LAYER_IDS.land,
      LAYER_IDS.hatch,
      "road",
      LAYER_IDS.symbols,
      LAYER_IDS.pickedCasing,
      LAYER_IDS.picked,
      LAYER_IDS.ring,
      "label",
    ]);
    const land = map.getLayer(LAYER_IDS.land)!;
    expect(land.paint).toMatchObject({ "fill-antialias": false });
    expect(land.paint).not.toHaveProperty("fill-opacity");
    expect(map.getLayer(LAYER_IDS.hatch)!["filter"]).toEqual(["==", ["get", "l"], 1]);
    expect(map.getLayer(LAYER_IDS.symbols)!["minzoom"]).toBe(12);
    expect(map.hasImage(HATCH_ID)).toBe(true);
    expect(map.hasImage(symbolImageId("pine"))).toBe(true);
    expect(map.getSource(SOURCE_IDS.land)!.spec["url"]).toMatch(/oldmap\.pmtiles\?v=a{12}$/);
    expect(map.getSource(SOURCE_IDS.symbols)!.spec["url"]).toMatch(/oldmap-symbols\.pmtiles\?v=b{12}$/);
  });

  it("보는 지도를 바꾸면 색을 바꾸고, 빗금은 옛 땅 쓰임에서만, 점은 켠 때만 보인다", () => {
    const { map, overlay } = attached();
    expect(map.getLayer(LAYER_IDS.hatch)!.layout).toMatchObject({ visibility: "visible" });
    expect(map.getLayer(LAYER_IDS.symbols)!.layout).toMatchObject({ visibility: "none" });
    overlay.setView(view({ mode: "change", symbols: true }));
    expect(map.getLayer(LAYER_IDS.land)!.paint!["fill-color"]).toEqual(fillColor(result, "change"));
    expect(map.getLayer(LAYER_IDS.hatch)!.layout).toMatchObject({ visibility: "none" });
    expect(map.getLayer(LAYER_IDS.symbols)!.layout).toMatchObject({ visibility: "visible" });
  });

  it("고른 칸의 테두리와 가운데를 그린다", () => {
    const { map, overlay } = attached();
    const picked = cellAt([129.2247, 35.8562]);
    overlay.setView(view({ picked }));
    const data = map.getSource(SOURCE_IDS.picked)!.data as { features: { geometry: { type: string } }[] };
    expect(data.features.map((item) => item.geometry.type)).toEqual(["Polygon", "Point"]);
  });

  it("누른 자리의 값을 읽는다. 없는 `c`는 null이고, 받는 중에는 '없음'이라 하지 않는다", () => {
    const { map, overlay } = attached();
    map.queryRenderedFeatures.mockReturnValueOnce([{ properties: { k: 0, l: 1, n: 0 } }]);
    expect(overlay.lookup([129.2, 35.8])).toEqual({ k: 0, l: 1, n: 0, c: null });
    map.queryRenderedFeatures.mockReturnValueOnce([{ properties: { k: 4, l: 3, n: 0, c: 0 } }]);
    expect(overlay.lookup([129.2, 35.8])).toEqual({ k: 4, l: 3, n: 0, c: 0 });
    map.queryRenderedFeatures.mockReturnValue([]);
    map.loadingSources.add(SOURCE_IDS.land);
    expect(overlay.lookup([129.2, 35.8])).toBe("waiting");
    map.loadingSources.clear();
    expect(overlay.lookup([129.2, 35.8])).toBe("none");
  });

  it("칸 타일의 가장 작은 줌보다 멀리 가지 못하게 한다", () => {
    const map = new ProjectingMap({ style: structuredClone(BASE_STYLE) });
    new OldmapOverlay(view(), vi.fn()).attach(map as never, "label");
    expect(map.setMinZoom).toHaveBeenCalledExactlyOnceWith(9);
  });

  it("지도 위에는 옛 지도의 출처와 짧은 표기를 적는다", () => {
    const map = new ProjectingMap({ style: structuredClone(BASE_STYLE) });
    new OldmapOverlay(view(), vi.fn()).attach(map as never, "label");
    const source = map.getSource(SOURCE_IDS.land) as unknown as { spec: { attribution: string } };
    expect(source.spec.attribution).toBe(
      "시험용 옛 지도 출처 | © ESA WorldCover 2021 | Copernicus DEM | © OpenStreetMap contributors",
    );
  });

  it("지도 파일의 실패를 종류마다 알리고, 다시 받으면 그 소스만 새로 넣는다", () => {
    const { map, overlay, onTileError } = attached();
    onTileError.mockClear();
    map.emit("error", { sourceId: SOURCE_IDS.symbols });
    expect(onTileError).toHaveBeenLastCalledWith("symbols", true);
    const land = map.getSource(SOURCE_IDS.land);
    const symbols = map.getSource(SOURCE_IDS.symbols);
    overlay.reload("symbols");
    expect(onTileError).toHaveBeenLastCalledWith("symbols", false);
    expect(map.getSource(SOURCE_IDS.land)).toBe(land);
    expect(map.getSource(SOURCE_IDS.symbols)).not.toBe(symbols);
    expect(ids(map).indexOf(LAYER_IDS.symbols)).toBeLessThan(ids(map).indexOf(LAYER_IDS.pickedCasing));
    map.emit("error", { sourceId: SOURCE_IDS.land });
    overlay.reload("land");
    expect(ids(map).slice(0, 4)).toEqual(["bg", LAYER_IDS.land, LAYER_IDS.hatch, "road"]);
  });

  it("떼면 자기가 넣은 것을 모두 지운다", () => {
    setLanguage("ko");
    const { map, overlay } = attached();
    overlay.detach(map as never);
    expect(ids(map)).toEqual(["bg", "road", "label"]);
    expect(map.getSource(SOURCE_IDS.land)).toBeUndefined();
  });
});

import type { Map as MapLibreMap } from "maplibre-gl";
import { beforeEach, describe, expect, it } from "vitest";
import { OTHER_SQUARE, SQUARE } from "@/lib/zone/testing";
import { ZONE_LAYER_IDS, ZONE_SOURCE_ID, ZoneLayers, type ZoneLayerState } from "@/lib/zone/map-layers";
import { FakeMap, type FakeLayer } from "@/test-utils/fake-maplibre";

const STYLE = { version: 8, sources: {}, layers: [{ id: "labels", type: "symbol" }] };

const twoZones: ZoneLayerState = {
  zones: [
    { id: "a", geometry: SQUARE },
    { id: "b", geometry: OTHER_SQUARE },
  ],
  selectedId: "a",
  hiddenId: null,
};

interface Feature {
  properties: { selected: boolean };
  geometry: unknown;
}

const featuresOf = (map: FakeMap): Feature[] =>
  (map.getSource(ZONE_SOURCE_ID)?.data as { features: Feature[] }).features;

const layerIds = (map: FakeMap): string[] => map.layers.map((layer) => layer.id);
const paintOf = (map: FakeMap, id: string): FakeLayer["paint"] => map.getLayer(id)?.paint;

let map: FakeMap;
const asMap = (fake: FakeMap) => fake as unknown as MapLibreMap;

beforeEach(() => {
  map = new FakeMap({ style: STYLE });
});

describe("저장한 구역의 지도 레이어", () => {
  it("지명 아래에 밝은 테두리와 선을 차례로 넣고 모든 구역을 그린다", () => {
    const layers = new ZoneLayers(twoZones);

    layers.attach(asMap(map), "labels");

    expect(layerIds(map)).toEqual([...ZONE_LAYER_IDS, "labels"]);
    expect(ZONE_LAYER_IDS.every((id) => id.startsWith("chigis-"))).toBe(true);
    expect(featuresOf(map).map((feature) => [feature.geometry, feature.properties.selected])).toEqual([
      // 선택한 구역을 마지막에 그려 다른 구역 위에 보이게 한다.
      [OTHER_SQUARE, false],
      [SQUARE, true],
    ]);
  });

  it("선택한 구역은 굵은 청록 선과 밝은 테두리, 나머지는 가는 선이고 면은 칠하지 않는다", () => {
    new ZoneLayers(twoZones).attach(asMap(map), undefined);
    const [casing, line] = ZONE_LAYER_IDS;
    const bySelection = (selected: number, other: number) => ["case", ["get", "selected"], selected, other];

    expect(paintOf(map, line)).toEqual({ "line-color": "#0a6652", "line-width": bySelection(3.5, 2) });
    expect(paintOf(map, casing)).toEqual({ "line-color": "#ffffff", "line-width": bySelection(7, 4.5) });
    // 면을 칠하면 안쪽의 위험도 등급 색이 옆 등급과 구별되지 않는다.
    expect(map.layers.filter((layer) => layer.source === ZONE_SOURCE_ID).map((layer) => layer.type)).toEqual([
      "line",
      "line",
    ]);
  });

  it("고치는 중인 구역은 편집 도구가 그리므로 뺀다", () => {
    const layers = new ZoneLayers(twoZones);
    layers.attach(asMap(map), undefined);

    layers.setState({ ...twoZones, hiddenId: "a" });

    expect(featuresOf(map).map((feature) => feature.geometry)).toEqual([OTHER_SQUARE]);
  });

  it("배경지도를 바꾸는 동안에는 지도를 건드리지 않고, 새 스타일에 지금 상태를 다시 넣는다", () => {
    const layers = new ZoneLayers(twoZones);
    layers.attach(asMap(map), undefined);
    const source = map.getSource(ZONE_SOURCE_ID)!;

    layers.release();
    layers.setState({ ...twoZones, zones: [twoZones.zones[0]!] });
    expect(source.setData).not.toHaveBeenCalled();

    map.setStyle(STYLE);
    layers.attach(asMap(map), "labels");

    expect(layerIds(map)).toEqual([...ZONE_LAYER_IDS, "labels"]);
    expect(featuresOf(map)).toHaveLength(1);
  });

  it("등록을 풀면 자기 레이어와 소스만 지운다", () => {
    const layers = new ZoneLayers(twoZones);
    layers.attach(asMap(map), "labels");

    layers.detach(asMap(map));

    expect(layerIds(map)).toEqual(["labels"]);
    expect(map.getSource(ZONE_SOURCE_ID)).toBeUndefined();
    // 스타일이 이미 바뀌어 없어진 뒤에 불려도 괜찮다.
    expect(() => layers.detach(asMap(map))).not.toThrow();
  });
});

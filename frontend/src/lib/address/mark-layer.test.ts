import type { Map as MapLibreMap } from "maplibre-gl";
import { describe, expect, it } from "vitest";
import type { LonLat } from "@/lib/api";
import { OverlayRegistry } from "@/lib/map/overlays";
import { FakeMap } from "@/test-utils/fake-maplibre";
import { AddressMarkLayer, MARK_LAYER_IDS, MARK_SOURCE_ID, circleRing, markData } from "./mark-layer";
import { makePlace, POINT } from "./testing";

/*
 * 아래 참조 값은 pyproj로 만들었다: EPSG:5179의 가운데에서 45°씩 돈 원 위의 점과,
 * 서버가 `bounds`를 만드는 방법(5179의 네모 네 모서리를 경위도로 바꾼 최솟값·최댓값, 소수 6자리).
 */
interface Reference {
  lon: number;
  lat: number;
  radius: number;
  box: [number, number, number, number];
  points: [number, number][];
}

const REFERENCES: readonly Reference[] = [
  {
    lon: 129.2,
    lat: 35.8,
    radius: 100,
    box: [129.198875, 35.799083, 129.201125, 35.800917],
    points: [
      [129.2011063, 35.7999843],
      [129.2007958, 35.8006262],
      [129.2000192, 35.8009012],
      [129.1992313, 35.8006483],
      [129.1988937, 35.8000156],
      [129.1992042, 35.7993738],
      [129.1999808, 35.7990988],
      [129.2007687, 35.7993517],
    ],
  },
  {
    lon: 129.2,
    lat: 35.8,
    radius: 500,
    box: [129.194373, 35.795416, 129.205628, 35.804584],
    points: [
      [129.2055313, 35.7999216],
      [129.2039793, 35.8031309],
      [129.200096, 35.8045061],
      [129.1961565, 35.8032416],
      [129.1944687, 35.8000781],
      [129.196021, 35.7968689],
      [129.199904, 35.7954939],
      [129.2038432, 35.7967583],
    ],
  },
  {
    lon: 129.45,
    lat: 35.75,
    radius: 150,
    box: [129.448309, 35.748621, 129.451691, 35.751379],
    points: [
      [129.4516581, 35.7499731],
      [129.4511958, 35.7509368],
      [129.450033, 35.7513517],
      [129.4488508, 35.7509748],
      [129.4483419, 35.7500269],
      [129.4488042, 35.7490632],
      [129.449967, 35.7486483],
      [129.4511491, 35.7490252],
    ],
  },
  {
    lon: 129.45,
    lat: 35.75,
    radius: 300,
    box: [129.446618, 35.747243, 129.453382, 35.752757],
    points: [
      [129.4533162, 35.7499462],
      [129.4523916, 35.7518735],
      [129.450066, 35.7527033],
      [129.4477017, 35.7519495],
      [129.4466838, 35.7500537],
      [129.4476085, 35.7481265],
      [129.449934, 35.7472967],
      [129.4522982, 35.7480504],
    ],
  },
];

/** 가까운 거리에서 쓰는 어림 환산(m) */
const metersAt = (lat: number) => ({ x: 111_320 * Math.cos((lat * Math.PI) / 180), y: 110_950 });

/** 점에서 꺾은선까지의 거리(m) */
function distanceToRing([lon, lat]: [number, number], ring: readonly [number, number][], at: LonLat): number {
  const unit = metersAt(at.lat);
  const flat = ring.map(([x, y]) => [(x - at.lon) * unit.x, (y - at.lat) * unit.y] as const);
  const px = (lon - at.lon) * unit.x;
  const py = (lat - at.lat) * unit.y;
  let best = Number.POSITIVE_INFINITY;
  for (let index = 1; index < flat.length; index += 1) {
    const [x1, y1] = flat[index - 1]!;
    const [x2, y2] = flat[index]!;
    const length = (x2 - x1) ** 2 + (y2 - y1) ** 2;
    const along = length === 0 ? 0 : Math.max(0, Math.min(1, ((px - x1) * (x2 - x1) + (py - y1) * (y2 - y1)) / length));
    best = Math.min(best, Math.hypot(px - x1 - along * (x2 - x1), py - y1 - along * (y2 - y1)));
  }
  return best;
}

const halfExtent = (ring: readonly [number, number][]) => ({
  lon: (Math.max(...ring.map(([x]) => x)) - Math.min(...ring.map(([x]) => x))) / 2,
  lat: (Math.max(...ring.map(([, y]) => y)) - Math.min(...ring.map(([, y]) => y))) / 2,
});

describe("어림 원의 크기", () => {
  it.each(REFERENCES)("$lon, $lat의 $radius m 원은 5179의 원과 1m 안에서 맞는다", ({ lon, lat, radius, points }) => {
    const center = { lon, lat };
    const ring = circleRing(center, radius);

    for (const point of points) expect(distanceToRing(point, ring, center)).toBeLessThan(1);
    expect(ring[0]).toEqual(ring.at(-1));
  });

  it.each(REFERENCES)("$radius m 원과 서버의 bounds는 격자 회전만큼만 다르다", ({ lon, lat, radius, box }) => {
    const { lon: halfLon, lat: halfLat } = halfExtent(circleRing({ lon, lat }, radius));
    // 5179 격자의 북쪽이 진북에서 돌아간 각(자오선 127.5°와의 차이)
    const gamma = ((lon - 127.5) * Math.PI) / 180 * Math.sin((lat * Math.PI) / 180);
    const turned = Math.cos(gamma) + Math.sin(gamma);
    const unit = metersAt(lat);

    expect(Math.abs(halfLon * turned - (box[2] - box[0]) / 2) * unit.x).toBeLessThan(1);
    expect(Math.abs(halfLat * turned - (box[3] - box[1]) / 2) * unit.y).toBeLessThan(1);
    // 원은 네모 안에 들어간다.
    expect(halfLon).toBeLessThan((box[2] - box[0]) / 2);
  });

  it("API 문서의 예(회전이 없는 네모)와는 그대로 1m 안에서 맞는다", () => {
    const [west, south, east, north] = [129.19834, 35.79865, 129.20166, 35.80135];
    const { lon, lat } = halfExtent(circleRing(POINT, 150));
    const unit = metersAt(POINT.lat);

    expect(Math.abs(lon - (east - west) / 2) * unit.x).toBeLessThan(1);
    expect(Math.abs(lat - (north - south) / 2) * unit.y).toBeLessThan(1);
  });
});

type Features = { features: { geometry: { type: string; coordinates: unknown } }[] };
const kinds = (data: ReturnType<typeof markData>) =>
  (data as unknown as Features).features.map((feature) => feature.geometry.type);

describe("자리의 종류마다 다른 표시", () => {
  it.each([
    ["entrance", ["Point"]],
    ["shops", ["Polygon", "Point"]],
    ["road_shape", ["Polygon"]],
    ["town", ["Polygon"]],
  ] as const)("%s: %j", (basis, expected) => {
    expect(kinds(markData(makePlace(basis)))).toEqual(expected);
  });

  it("어림한 자리에는 가운데 점이 없다", () => {
    for (const basis of ["same_number", "road_shape", "neighbours", "lots"] as const) {
      expect(kinds(markData(makePlace(basis)))).not.toContain("Point");
    }
  });

  it("범위만 알면 서버의 네모를 그대로 그린다", () => {
    const [feature] = (markData(makePlace("town")) as unknown as Features).features;

    expect(feature!.geometry.coordinates).toEqual([
      [
        [129.19, 35.79],
        [129.21, 35.79],
        [129.21, 35.81],
        [129.19, 35.81],
        [129.19, 35.79],
      ],
    ]);
  });

  it("고른 주소가 없으면 아무것도 그리지 않는다", () => {
    expect(kinds(markData(null))).toEqual([]);
  });
});

/** 지도와 새 표시. 지명 레이어 하나가 있는 가짜 지도에 붙인다. */
function attached(place = makePlace("shops")) {
  const map = new FakeMap({ style: { sources: {}, layers: [{ id: "label", type: "symbol" }] } });
  const layer = new AddressMarkLayer(place);
  layer.attach(map as unknown as MapLibreMap, "label");
  return { map, layer };
}

const data = (map: FakeMap) => map.getSource(MARK_SOURCE_ID)!.data as Features;

describe("표시를 지도에 붙이고 뗀다", () => {
  it("지명 아래에 흰 테두리, 점선, 점의 순서로 넣고 면은 칠하지 않는다", () => {
    const { map } = attached();

    expect(map.layers.map((layer) => layer.id)).toEqual([...MARK_LAYER_IDS, "label"]);
    expect(map.layers.map((layer) => layer.type)).not.toContain("fill");
    const colors = map.layers.flatMap((layer) =>
      Object.entries(layer.paint ?? {})
        .filter(([name]) => name.endsWith("color"))
        .map(([, value]) => value),
    );
    expect(new Set(colors)).toEqual(new Set(["#ffffff", "#1b262b"]));
    expect(map.getLayer(MARK_LAYER_IDS[1])?.paint).toHaveProperty("line-dasharray");
    expect(map.getLayer(MARK_LAYER_IDS[2])?.filter).toEqual(["==", ["geometry-type"], "Point"]);
  });

  it("주소가 바뀌면 그림을 바꾸고, 지우면 비운다", () => {
    const { map, layer } = attached();
    expect(data(map).features).toHaveLength(2);

    layer.setPlace(makePlace("road_shape"));
    expect(data(map).features).toHaveLength(1);

    layer.setPlace(null);
    expect(data(map).features).toHaveLength(0);
  });

  it("스타일을 바꾸는 동안에는 지도를 건드리지 않고, 다시 붙으면 지금 주소를 그린다", () => {
    const { map, layer } = attached();
    const source = map.getSource(MARK_SOURCE_ID)!;
    const calls = source.setData.mock.calls.length;

    layer.release();
    layer.setPlace(makePlace("town"));
    expect(source.setData.mock.calls.length).toBe(calls);

    map.setStyle({ sources: {}, layers: [{ id: "label", type: "symbol" }] });
    layer.attach(map as unknown as MapLibreMap, "label");

    expect(map.layers.map((item) => item.id)).toEqual([...MARK_LAYER_IDS, "label"]);
    expect(data(map).features.map((feature) => feature.geometry.type)).toEqual(["Polygon"]);
  });

  it("두 번 붙여도 겹치지 않고, 떼면 넣은 것만 지운다", () => {
    const { map, layer } = attached();
    layer.attach(map as unknown as MapLibreMap, "label");
    expect(map.layers).toHaveLength(4);

    layer.detach(map as unknown as MapLibreMap);

    expect(map.layers.map((item) => item.id)).toEqual(["label"]);
    expect(map.getSource(MARK_SOURCE_ID)).toBeUndefined();
  });

  it("화면의 그림 목록에 등록하면 새 스타일이 준비될 때마다 다시 넣는다", () => {
    const registry = new OverlayRegistry();
    const map = new FakeMap({ style: { sources: {}, layers: [{ id: "label", type: "symbol" }] } });
    const layer = new AddressMarkLayer(makePlace("shops"));
    const unregister = registry.register(layer);
    registry.mapCreated(map as unknown as MapLibreMap);
    const anchors = { backdrop: undefined, base: undefined, top: "label" };

    registry.styleReady(map as unknown as MapLibreMap, anchors);
    registry.styleCleared();
    map.setStyle({ sources: {}, layers: [{ id: "label", type: "symbol" }] });
    registry.styleReady(map as unknown as MapLibreMap, anchors);

    expect(map.layers.map((item) => item.id)).toEqual([...MARK_LAYER_IDS, "label"]);
    unregister();
    expect(map.layers.map((item) => item.id)).toEqual(["label"]);
  });
});

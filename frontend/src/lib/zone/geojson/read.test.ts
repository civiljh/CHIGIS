/** 시험 자료의 좌표와 이름은 지어낸 것이다. */
import { describe, expect, it, vi } from "vitest";
import type { Bounds } from "@/lib/api";
import { emptyConditionForm } from "@/lib/zone/conditions";
import { loadZones, saveZones } from "@/lib/zone/storage";
import { memoryStorage } from "@/lib/zone/testing";
import { MAX_CANDIDATES, MAX_FILE_BYTES, readGeoJson, readZoneFile, type Candidate, type ReadOutcome } from "./read";

const BOUNDS: Bounds = [128.97, 35.63, 129.56, 36.09];

type Ring = number[][];

/** 왼쪽 아래 점과 한 변(도)으로 만든 시계 반대 방향 사각형 */
const square = (x: number, y: number, size = 0.002): Ring => {
  const east = Number((x + size).toFixed(8));
  const north = Number((y + size).toFixed(8));
  return [
    [x, y],
    [east, y],
    [east, north],
    [x, north],
    [x, y],
  ];
};
const SQUARE = square(129.3, 35.9);

const feature = (geometry: unknown, properties: unknown = {}) => ({ type: "Feature", properties, geometry });
const polygon = (...rings: unknown[]) => ({ type: "Polygon", coordinates: rings });
const collection = (...features: unknown[]) => ({ type: "FeatureCollection", features });
const read = (value: unknown, bounds: Bounds = BOUNDS) => readGeoJson(JSON.stringify(value), bounds);

function candidates(outcome: ReadOutcome): readonly Candidate[] {
  if (!outcome.ok) throw new Error(`읽지 못했다: ${outcome.problem.kind}`);
  return outcome.candidates;
}

const only = (value: unknown): Candidate => {
  const found = candidates(read(value));
  expect(found).toHaveLength(1);
  return found[0]!;
};

const problemOf = (value: unknown) => only(value).problem;

const kind = (value: unknown) => {
  const outcome = read(value);
  return outcome.ok ? null : outcome.problem.kind;
};

// GDAL 3.12.4(pyogrio)가 적은 모양 그대로. 좌표는 지어낸 것이다.
const GDAL_DEFAULT = `{
"type": "FeatureCollection",
"name": "gdal_default_4326",
"crs": { "type": "name", "properties": { "name": "urn:ogc:def:crs:OGC:1.3:CRS84" } },
"features": [
{ "type": "Feature", "properties": { "name": "구멍 있는 부지", "memo": "a" }, "geometry": { "type": "Polygon", "coordinates": [ [ [ 129.3, 35.9 ], [ 129.304, 35.9 ], [ 129.304, 35.904 ], [ 129.3, 35.904 ], [ 129.3, 35.9 ] ], [ [ 129.301, 35.901 ], [ 129.302, 35.901 ], [ 129.302, 35.902 ], [ 129.301, 35.902 ], [ 129.301, 35.901 ] ] ] } },
{ "type": "Feature", "properties": { "name": "두 조각", "memo": "b" }, "geometry": { "type": "MultiPolygon", "coordinates": [ [ [ [ 129.31, 35.91 ], [ 129.312, 35.91 ], [ 129.312, 35.912 ], [ 129.31, 35.912 ], [ 129.31, 35.91 ] ] ], [ [ [ 129.32, 35.92 ], [ 129.322, 35.92 ], [ 129.322, 35.922 ], [ 129.32, 35.922 ], [ 129.32, 35.92 ] ] ] ] } },
{ "type": "Feature", "properties": { "name": null, "memo": "c" }, "geometry": { "type": "Polygon", "coordinates": [ [ [ 129.33, 35.93 ], [ 129.332, 35.93 ], [ 129.332, 35.932 ], [ 129.33, 35.932 ], [ 129.33, 35.93 ] ] ] } }
]
}`;

describe("GDAL(QGIS)이 만든 파일", () => {
  it.each([
    ["기본값(crs CRS84)", GDAL_DEFAULT],
    ["RFC 7946(crs 없음)", GDAL_DEFAULT.replace(/"crs".*\n/, "")],
  ])("%s: 구멍은 두 고리, 여러 면은 면마다, 이름이 없으면 null", (_, text) => {
    const found = candidates(readGeoJson(text, BOUNDS));

    expect(found.map((item) => [item.order, item.name, item.problem])).toEqual([
      [1, "구멍 있는 부지", null],
      [2, "두 조각 (1)", null],
      [3, "두 조각 (2)", null],
      [4, null, null],
    ]);
    expect(found[0]!.geometry?.coordinates).toHaveLength(2);
    expect(found[1]!.geometry?.coordinates).toHaveLength(1);
    expect(found[0]!.areaM2).toBeGreaterThan(found[1]!.areaM2! * 2);
    expect(found[0]!.form).toBeNull();
    expect(found[0]!.formDropped).toBe(false);
  });

  it("5186 좌표의 파일은 좌표계 이름을 알리고 통째로 거절한다", () => {
    const text = `{
"type": "FeatureCollection",
"name": "gdal_5186",
"crs": { "type": "name", "properties": { "name": "urn:ogc:def:crs:EPSG::5186" } },
"features": [
{ "type": "Feature", "properties": { "name": "구멍 있는 부지" }, "geometry": { "type": "Polygon", "coordinates": [ [ [ 407655.546479791984893, 369393.55919093976263 ], [ 408016.74780851684045, 369402.073341537849046 ], [ 408006.273714125854895, 369846.015090168220922 ], [ 407655.546479791984893, 369393.55919093976263 ] ] ] } }
]
}`;

    expect(readGeoJson(text, BOUNDS)).toEqual({ ok: false, problem: { kind: "crs", name: "EPSG:5186" } });
  });
});

describe("좌표계", () => {
  const withCrs = (crs: unknown) => ({ ...collection(feature(polygon(SQUARE))), crs });
  const named = (name: string) => withCrs({ type: "name", properties: { name } });

  it.each([
    "urn:ogc:def:crs:OGC:1.3:CRS84",
    "urn:ogc:def:crs:OGC::CRS84",
    "OGC:CRS84",
    "CRS84",
    "urn:ogc:def:crs:EPSG::4326",
    "urn:ogc:def:crs:EPSG:6.6:4326",
    "EPSG:4326",
    "epsg:4326",
    "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
  ])("경위도(%s)는 읽는다", (name) => {
    expect(only(named(name)).problem).toBeNull();
  });

  it("crs가 없으면 경위도로 본다", () => {
    expect(only(collection(feature(polygon(SQUARE)))).problem).toBeNull();
  });

  it.each([
    ["urn:ogc:def:crs:EPSG::5186", "EPSG:5186"],
    ["EPSG:5179", "EPSG:5179"],
    ["urn:ogc:def:crs:EPSG::43260", "EPSG:43260"],
    ["urn:ogc:def:crs:OGC:1.3:CRS83", "urn:ogc:def:crs:OGC:1.3:CRS83"],
  ])("다른 좌표계(%s)는 이름 %s로 거절한다", (name, shown) => {
    expect(read(named(name))).toEqual({ ok: false, problem: { kind: "crs", name: shown } });
  });

  it.each([
    ["연결 형식", { type: "link", properties: { href: "https://example.org/crs" } }],
    ["null", null],
    ["빈 객체", {}],
  ])("읽을 수 없는 crs(%s)는 이름 없이 거절한다", (_, crs) => {
    expect(read(withCrs(crs))).toEqual({ ok: false, problem: { kind: "crs", name: null } });
  });

  it("긴 이름은 80자까지만 알린다", () => {
    expect(read(named("x".repeat(200)))).toEqual({ ok: false, problem: { kind: "crs", name: "x".repeat(80) } });
  });

  it.each([
    ["항목(Feature)", collection({ ...feature(polygon(SQUARE)), crs: { type: "name", properties: { name: "EPSG:5186" } } })],
    ["도형", collection(feature({ ...polygon(SQUARE), crs: { type: "name", properties: { name: "EPSG:5186" } } }))],
    ["맨 위 도형", { ...polygon(SQUARE), crs: { type: "name", properties: { name: "EPSG:5186" } } }],
  ])("%s에 적힌 다른 좌표계도 파일 전체를 거절한다", (_, value) => {
    expect(kind(value)).toBe("crs");
  });

  it("경위도 범위를 벗어난 값은 crs가 없어도, CRS84라고 적었어도 거절한다", () => {
    const projected = [
      [407_655, 369_393],
      [408_016, 369_402],
      [408_006, 369_846],
      [407_655, 369_393],
    ];
    expect(kind(collection(feature(polygon(projected))))).toBe("notLonLat");
    expect(kind({ ...collection(feature(polygon(projected))), crs: { properties: { name: "CRS84" } } })).toBe(
      "notLonLat",
    );
  });

  it("경도와 위도가 뒤바뀐 것으로 보이면 그렇게 알리고 거절한다", () => {
    const swapped = SQUARE.map(([lon, lat]) => [lat!, lon!]);

    expect(kind(collection(feature(polygon(SQUARE)), feature(polygon(swapped))))).toBe("swapped");
  });

  it("점과 선의 좌표는 보지 않고, 면이 하나도 없으면 면이 없다고 알린다", () => {
    const lines = feature({ type: "LineString", coordinates: [[407_655, 369_393], [408_016, 369_402]] });

    expect(kind(collection(lines))).toBe("noPolygon");
    expect(only(collection(lines, feature(polygon(SQUARE)))).problem).toBeNull();
  });
});

describe("파일의 구조", () => {
  it.each([
    ["빈 글", ""],
    ["공백만", " \n\t "],
  ])("%s은 빈 파일이다", (_, text) => {
    expect(readGeoJson(text, BOUNDS)).toEqual({ ok: false, problem: { kind: "empty" } });
  });

  it.each(["{", "name,lon,lat\n", "{'type': 'Feature'}"])("읽을 수 없는 글(%s)", (text) => {
    expect(readGeoJson(text, BOUNDS)).toEqual({ ok: false, problem: { kind: "notReadable" } });
  });

  it.each([
    ["배열", [1, 2]],
    ["숫자", 3],
    ["type 없음", { features: [] }],
    ["다른 형식", { type: "Topology", objects: {} }],
    ["features가 배열이 아님", { type: "FeatureCollection", features: {} }],
  ])("지도 도형이 아닌 것(%s)은 거절한다", (_, value) => {
    expect(kind(value)).toBe("notGeoJson");
  });

  it("점, 선, 그 밖의 항목은 건너뛰고 수를 센다", () => {
    const outcome = read(
      collection(
        feature({ type: "Point", coordinates: [129.3, 35.9] }),
        feature({ type: "MultiPoint", coordinates: [[129.3, 35.9]] }),
        feature({ type: "LineString", coordinates: [[129.3, 35.9], [129.31, 35.91]] }),
        feature({ type: "MultiLineString", coordinates: [] }),
        feature(null),
        feature({ type: "GeometryCollection", geometries: [polygon(SQUARE)] }),
        "항목이 아님",
        feature({ type: "MultiPolygon", coordinates: [] }),
        feature(polygon(SQUARE)),
      ),
    );

    expect(outcome.ok && outcome.skipped).toEqual({ points: 2, lines: 2, others: 4 });
    expect(candidates(outcome)).toHaveLength(1);
  });

  it.each([
    ["빈 목록", collection(), { points: 0, lines: 0, others: 0 }],
    ["점만", collection(feature({ type: "Point", coordinates: [129.3, 35.9] })), { points: 1, lines: 0, others: 0 }],
    ["맨 위가 점", { type: "Point", coordinates: [129.3, 35.9] }, { points: 1, lines: 0, others: 0 }],
  ])("읽을 면이 없으면(%s) 건너뛴 수를 함께 알린다", (_, value, skipped) => {
    expect(read(value)).toEqual({ ok: false, problem: { kind: "noPolygon", skipped } });
  });

  it.each([
    ["Polygon", polygon(SQUARE)],
    ["MultiPolygon", { type: "MultiPolygon", coordinates: [[SQUARE]] }],
    ["Feature", feature(polygon(SQUARE))],
  ])("맨 위가 %s여도 읽는다", (_, value) => {
    expect(only(value).problem).toBeNull();
  });

  it(`면이 ${MAX_CANDIDATES}개를 넘으면 처음 ${MAX_CANDIDATES}개만 준다`, () => {
    const features = Array.from({ length: MAX_CANDIDATES + 3 }, (_, index) =>
      feature(polygon(square(129.2 + (index % 20) * 0.005, 35.7 + Math.floor(index / 20) * 0.005))),
    );

    const outcome = read(collection(...features));

    expect(candidates(outcome)).toHaveLength(MAX_CANDIDATES);
    expect(outcome.ok && outcome.total).toBe(MAX_CANDIDATES + 3);
    expect(candidates(outcome).at(-1)!.order).toBe(MAX_CANDIDATES);
  });
});

describe("좌표 정리", () => {
  it("높이 값은 버리고 8자리로 반올림하며 잇따른 같은 점은 뺀다", () => {
    const ring = [
      [129.300000001, 35.9, 10],
      [129.303, 35.9, 11],
      [129.303000001, 35.900000001, 12],
      [129.303, 35.902, 13],
      [129.3, 35.902, 14],
      [129.300000001, 35.9, 10],
    ];

    expect(only(polygon(ring)).geometry?.coordinates).toEqual([
      [
        [129.3, 35.9],
        [129.303, 35.9],
        [129.303, 35.902],
        [129.3, 35.902],
        [129.3, 35.9],
      ],
    ]);
  });

  it("구멍은 그대로 두고, 방향도 바꾸지 않는다", () => {
    const hole = square(129.3005, 35.9005, 0.001);

    expect(only(polygon(SQUARE, hole)).geometry?.coordinates).toEqual([SQUARE, hole]);
  });

  it("고리가 닫혀 있지 않으면 닫지 않고 거절한다", () => {
    expect(problemOf(polygon(SQUARE.slice(0, -1)))).toBe("notClosed");
    expect(problemOf(polygon(SQUARE, square(129.3005, 35.9005, 0.001).slice(0, -1)))).toBe("notClosed");
  });

  it.each([
    ["고리가 없음", polygon()],
    ["빈 고리", polygon([])],
    ["점 하나", polygon([[129.3, 35.9]])],
    ["서로 다른 점이 둘", polygon([[129.3, 35.9], [129.31, 35.91], [129.3, 35.9]])],
    ["반올림하면 점 하나", polygon([[129.3, 35.9], [129.300000001, 35.9], [129.3, 35.900000001], [129.3, 35.9]])],
    ["글자", polygon([["129.3", 35.9], [129.31, 35.9], [129.31, 35.91], ["129.3", 35.9]])],
    ["값이 하나뿐인 위치", polygon([[129.3], [129.31, 35.9], [129.31, 35.91], [129.3]])],
    ["위치가 배열이 아님", polygon([129.3, 35.9, 129.31, 35.9])],
    ["coordinates가 배열이 아님", { type: "Polygon", coordinates: "x" }],
    ["여러 면의 coordinates가 배열이 아님", { type: "MultiPolygon", coordinates: "x" }],
    ["구멍의 점이 모자람", polygon(SQUARE, [[129.3005, 35.9005], [129.301, 35.9005], [129.3005, 35.9005]])],
  ])("점이 모자라거나 숫자가 아니면(%s) 쓸 수 없다", (_, geometry) => {
    expect(problemOf(feature(geometry))).toBe("badPoints");
  });

  it("무한대가 되는 숫자는 숫자가 아니다", () => {
    const text = '{"type":"Polygon","coordinates":[[[1e400,35.9],[129.31,35.9],[129.31,35.91],[1e400,35.9]]]}';

    expect(candidates(readGeoJson(text, BOUNDS))[0]!.problem).toBe("badPoints");
  });
});

describe("쓸 수 없는 모양", () => {
  /** 원을 따라 꼭짓점을 놓은 닫힌 고리 */
  const circle = (vertices: number, lon: number, lat: number, radius: number): Ring => {
    const points = Array.from({ length: vertices }, (_, index) => {
      const angle = (2 * Math.PI * index) / vertices;
      return [lon + radius * Math.cos(angle), lat + radius * Math.sin(angle)];
    });
    return [...points, points[0]!];
  };

  it("꼭짓점은 구멍을 포함해 2,000개까지다", () => {
    expect(problemOf(polygon(circle(2000, 129.3, 35.9, 0.01)))).toBeNull();
    expect(problemOf(polygon(circle(2001, 129.3, 35.9, 0.01)))).toBe("tooManyVertices");
    expect(problemOf(polygon(circle(1999, 129.3, 35.9, 0.01), circle(3, 129.3, 35.9, 0.001)))).toBe(
      "tooManyVertices",
    );
    // 면적은 그래도 알 수 있다.
    expect(only(polygon(circle(2001, 129.3, 35.9, 0.01))).areaM2).toBeGreaterThan(1_000_000);
  });

  it.each([
    ["100㎡보다 작음", square(129.3, 35.9, 0.00005), "tooSmall"],
    ["100㎢보다 큼", square(129.0, 35.7, 0.12), "tooLarge"],
    ["경주시 밖", square(126.97, 37.56), "outside"],
  ])("%s", (_, ring, expected) => {
    const item = only(polygon(ring));

    expect(item.problem).toBe(expected);
    expect(item.geometry).toBeNull();
    expect(item.areaM2).toBeGreaterThan(0);
  });

  it("범위에 조금이라도 걸치면 경주시 밖이 아니다", () => {
    expect(problemOf(polygon(square(129.559, 36.089)))).toBeNull();
    expect(problemOf(polygon(square(128.968, 35.628)))).toBeNull();
  });

  it("선이 스스로 만나면 쓸 수 없고 면적을 보이지 않는다", () => {
    const bowtie = [
      [129.2, 35.83],
      [129.21, 35.84],
      [129.21, 35.83],
      [129.2, 35.84],
      [129.2, 35.83],
    ];

    expect(only(polygon(bowtie))).toMatchObject({ problem: "crossing", geometry: null, areaM2: null });
    expect(problemOf(polygon(square(129.19, 35.82, 0.05), bowtie))).toBe("crossing");
  });

  it("구멍과 바깥 고리의 관계는 서버가 보므로 여기서 거르지 않는다", () => {
    expect(problemOf(polygon(SQUARE, square(129.35, 35.95, 0.001)))).toBeNull();
  });

  it("바깥 고리보다 큰 구멍처럼 면적이 0 이하이면 작다고 하고 면적을 보이지 않는다", () => {
    const item = only(polygon(square(129.3, 35.9, 0.001), square(129.31, 35.91, 0.003)));

    expect(item.problem).toBe("tooSmall");
    expect(item.areaM2).toBeNull();
  });
});

describe("이름", () => {
  const named = (properties: unknown) => only(feature(polygon(SQUARE), properties)).name;

  it("name, NAME, 이름, 명칭, title 순서로 글자인 첫 값을 쓴다", () => {
    expect(named({ title: "다섯째", 명칭: "넷째", 이름: "셋째", NAME: "둘째", name: "첫째" })).toBe("첫째");
    expect(named({ title: "다섯째", 명칭: "넷째", 이름: "셋째", NAME: "둘째" })).toBe("둘째");
    expect(named({ title: "다섯째", 명칭: "넷째", 이름: "셋째" })).toBe("셋째");
    expect(named({ title: "다섯째", 명칭: "넷째" })).toBe("넷째");
    expect(named({ title: "다섯째" })).toBe("다섯째");
  });

  it("글자가 아니거나 비어 있으면 다음 것을 본다", () => {
    expect(named({ name: 7, NAME: "   ", 이름: "\t 부지 \n" })).toBe("부지");
    expect(named({ name: null })).toBeNull();
    expect(named(null)).toBeNull();
    expect(named(["name"])).toBeNull();
  });

  it("글자 수(코드 포인트) 50자까지만 쓰고 앞뒤 공백을 지운다", () => {
    expect(named({ name: "가".repeat(60) })).toBe("가".repeat(50));
    expect(named({ name: "𠮷".repeat(60) })).toBe("𠮷".repeat(50));
    expect(named({ name: `${"가".repeat(49)} 나다` })).toBe("가".repeat(49));
    expect(named({ name: `  ${"가".repeat(50)}  ` })).toBe("가".repeat(50));
  });

  const split = (name: unknown, ...parts: Ring[]) =>
    candidates(read(feature({ type: "MultiPolygon", coordinates: parts.map((ring) => [ring]) }, { name }))).map(
      (item) => item.name,
    );

  it("여러 면은 파일에 나온 순서의 번호를 붙인다. 쓸 수 없는 면이 있어도 번호는 자리대로다", () => {
    const tiny = square(129.31, 35.91, 0.00005);

    expect(split("부지", SQUARE, tiny, square(129.32, 35.92))).toEqual(["부지 (1)", "부지 (2)", "부지 (3)"]);
  });

  it("번호까지 50자를 넘으면 앞 이름을 줄인다", () => {
    const two = [SQUARE, square(129.32, 35.92)] as const;

    expect(split("가".repeat(46), ...two)).toEqual([`${"가".repeat(46)} (1)`, `${"가".repeat(46)} (2)`]);
    expect(split("가".repeat(47), ...two)).toEqual([`${"가".repeat(46)} (1)`, `${"가".repeat(46)} (2)`]);
    expect([...split("𠮷".repeat(50), ...two)[0]!]).toHaveLength(50);
    // 줄인 끝의 공백은 지운다.
    expect(split(`${"가".repeat(45)} 나다`, ...two)[0]).toBe(`${"가".repeat(45)} (1)`);
  });

  it("면이 하나뿐인 MultiPolygon은 번호를 붙이지 않고, 이름이 없으면 번호도 없다", () => {
    expect(split("부지", SQUARE)).toEqual(["부지"]);
    expect(split("가".repeat(60), SQUARE)).toEqual(["가".repeat(50)]);
    expect(split(undefined, SQUARE, square(129.32, 35.92))).toEqual([null, null]);
  });

  it("__proto__ 같은 이름의 속성에 흔들리지 않는다", () => {
    const text = `{"type":"Feature","properties":{"__proto__":{"name":"가짜","source":"CHIGIS"},"constructor":"x","name":"진짜"},
      "geometry":${JSON.stringify(polygon(SQUARE))}}`;

    const found = candidates(readGeoJson(text, BOUNDS));

    expect(found[0]).toMatchObject({ name: "진짜", form: null, formDropped: false });
    expect(({} as { name?: string }).name).toBeUndefined();
  });

  it("__proto__만 있으면 이름이 없다", () => {
    const text = `{"type":"Feature","properties":{"__proto__":{"name":"가짜"}},"geometry":${JSON.stringify(polygon(SQUARE))}}`;

    expect(candidates(readGeoJson(text, BOUNDS))[0]!.name).toBeNull();
  });
});

describe("개발 조건", () => {
  const exported = {
    source: "CHIGIS",
    development_type: "industrial",
    building_area_m2: 12_000,
    infrastructure_area_m2: null,
    floors_above: 3,
    floors_below: 0,
    excavation_depth_m: 8.5,
    buffer_m: 700,
    risk_mean: 71.2,
    analysis_id: "R1-0000000000",
  };
  const readProperties = (properties: unknown) => only(feature(polygon(SQUARE), properties));

  it("이 화면에서 내보낸 파일이면 조건을 되살리고, 분석 결과는 읽지 않는다", () => {
    expect(readProperties(exported)).toMatchObject({
      formDropped: false,
      form: {
        developmentType: "industrial",
        buildingArea: "12000",
        infrastructureArea: "",
        floorsAbove: "3",
        floorsBelow: "0",
        excavationDepth: "8.5",
        buffer: "700",
      },
    });
    expect(Object.keys(readProperties(exported))).not.toContain("analysis");
  });

  it("개발 유형을 고르지 않았거나 값이 비면 새 구역의 값으로 둔다", () => {
    const item = readProperties({ source: "CHIGIS", development_type: null, building_area_m2: 100 });

    expect(item).toMatchObject({ formDropped: false, form: { developmentType: "", buildingArea: "100", buffer: "500" } });
    expect(readProperties({ source: "CHIGIS", development_type: "" }).form?.developmentType).toBe("");
  });

  it.each([
    ["모르는 개발 유형", { development_type: "castle" }],
    ["글자 숫자", { building_area_m2: "12000" }],
    ["범위 밖 주변 거리", { buffer_m: 5000 }],
    ["주변 거리가 정수가 아님", { buffer_m: 500.5 }],
    ["음수 면적", { building_area_m2: -1 }],
    ["층수가 정수가 아님", { floors_above: 1.5 }],
    ["글이 되면 지수 표기가 되는 작은 값", { excavation_depth_m: 1e-7 }],
    ["참/거짓", { floors_below: true }],
    ["객체", { infrastructure_area_m2: {} }],
  ])("하나라도 틀리면(%s) 조건은 버리고 모양과 이름만 쓴다", (_, wrong) => {
    const item = readProperties({ ...exported, name: "부지", ...wrong });

    expect(item).toMatchObject({ name: "부지", problem: null, form: null, formDropped: true });
  });

  it("source가 CHIGIS가 아니면 조건을 읽지 않는다", () => {
    expect(readProperties({ ...exported, source: "chigis" })).toMatchObject({ form: null, formDropped: false });
    expect(readProperties({ ...exported, source: undefined })).toMatchObject({ form: null, formDropped: false });
  });
});

describe("가져온 것은 저장했다 다시 읽어도 같다", () => {
  it("쓸 수 있는 면과 되살린 조건은 저장소의 확인을 통과한다", () => {
    const holed = polygon(SQUARE, square(129.3005, 35.9005, 0.001));
    const exported = { source: "CHIGIS", development_type: "road", building_area_m2: 0, buffer_m: 100, name: "부지" };
    const found = candidates(read(collection(feature(holed, exported), feature(polygon(SQUARE), { name: "가".repeat(80) }))));
    const zones = found.map((item, index) => ({
      id: `zone-${index}`,
      name: item.name!,
      geometry: item.geometry!,
      form: item.form ?? emptyConditionForm(),
    }));
    const storage = memoryStorage();

    expect(saveZones(storage, zones)).toBe(true);

    expect(loadZones(storage)).toEqual({ zones, lost: false, available: true });
  });
});

describe("파일 읽기", () => {
  const file = (content: BlobPart, name = "구역.geojson") => new File([content], name);
  const readFile = (content: BlobPart, name?: string) => readZoneFile(file(content, name), BOUNDS);
  const text = JSON.stringify(collection(feature(polygon(SQUARE))));

  it.each(["a.geojson", "a.json", "A.GEOJSON", "a.b.Json"])("%s를 읽는다", async (name) => {
    expect((await readFile(text, name)).ok).toBe(true);
  });

  it.each(["a.shp", "a.kml", "geojson", "a.geojson.zip"])("다른 확장자(%s)는 읽지 않는다", async (name) => {
    expect(await readFile(text, name)).toEqual({ ok: false, problem: { kind: "wrongType" } });
  });

  it("5MB까지는 읽고 넘으면 읽지 않는다", async () => {
    // 크기는 file.size만 본다. 큰 글을 실제로 만들면 바쁜 PC에서 시험 시간을 넘긴다.
    const sized = (size: number) => Object.defineProperty(file(text), "size", { value: size });
    const over = sized(MAX_FILE_BYTES + 1);
    const spy = vi.spyOn(over, "arrayBuffer");

    expect(MAX_FILE_BYTES).toBe(5_242_880);
    expect((await readZoneFile(sized(MAX_FILE_BYTES), BOUNDS)).ok).toBe(true);
    expect(await readZoneFile(over, BOUNDS)).toEqual({ ok: false, problem: { kind: "tooBig" } });
    expect(spy).not.toHaveBeenCalled();
  });

  it("앞의 BOM은 지우고 읽는다", async () => {
    expect((await readFile(`﻿${text}`)).ok).toBe(true);
  });

  it("UTF-8이 아닌 글자(EUC-KR)가 있으면 거절한다", async () => {
    // "가"의 EUC-KR 바이트
    const bytes = new Uint8Array([...new TextEncoder().encode('{"name":"'), 0xb0, 0xa1, ...new TextEncoder().encode('"}')]);

    expect(await readFile(bytes)).toEqual({ ok: false, problem: { kind: "encoding" } });
  });

  it("빈 파일과 읽지 못한 파일을 알린다", async () => {
    expect(await readFile("")).toEqual({ ok: false, problem: { kind: "empty" } });
    const locked = file(text);
    vi.spyOn(locked, "arrayBuffer").mockRejectedValue(new DOMException("x", "NotReadableError"));

    expect(await readZoneFile(locked, BOUNDS)).toEqual({ ok: false, problem: { kind: "unreadable" } });
  });
});

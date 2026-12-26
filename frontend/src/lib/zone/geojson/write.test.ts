/** 시험 자료의 좌표, 이름, 분석 수치는 지어낸 것이다(data_status "simulated"). */
import { afterEach, describe, expect, it } from "vitest";
import type { Bounds, PolygonGeometry } from "@/lib/api";
import { setLanguage, type Language } from "@/lib/i18n/language";
import { emptyConditionForm, type ConditionForm } from "@/lib/zone/conditions";
import type { ZoneRecord } from "@/lib/zone/record";
import { exportFileEn } from "@/lib/zone/messages.en";
import { exportFileKo } from "@/lib/zone/messages.ko";
import { buildZoneRequest } from "@/lib/zone/request";
import { SQUARE } from "@/lib/zone/testing";
import { makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { readGeoJson } from "./read";
import { EXPORT_NOTICE, buildZoneFile, exportFileName, type ExportZone } from "./write";

const BOUNDS: Bounds = [128.97, 35.63, 129.56, 36.09];

const zone = (overrides: Partial<ZoneRecord> = {}): ZoneRecord => ({
  id: "z-1",
  name: "구역 1",
  geometry: SQUARE,
  form: emptyConditionForm(),
  ...overrides,
});

const form = (values: Partial<ConditionForm> = {}): ConditionForm => ({ ...emptyConditionForm(), ...values });

interface Written {
  type: string;
  features: {
    type: string;
    properties: Record<string, unknown>;
    geometry: { type: string; coordinates: number[][][] };
  }[];
}

const written = (...items: ExportZone[]): Written => JSON.parse(buildZoneFile(items).text) as Written;
const single = (item: Partial<ZoneRecord> = {}, analysis: ExportZone["analysis"] = null) =>
  written({ zone: zone(item), analysis }).features[0]!;

const ALWAYS = [
  "name",
  "source",
  "development_type",
  "building_area_m2",
  "infrastructure_area_m2",
  "floors_above",
  "floors_below",
  "excavation_depth_m",
  "buffer_m",
];
const RESULT_ONLY = [
  "analysis_id",
  "model_version",
  "data_status",
  "analyzed_at",
  "area_m2",
  "analyzed_area_m2",
  "risk_mean",
  "risk_max",
  "confidence_mean",
  "confidence_min",
  "uncertainty_mean",
  "uncertainty_max",
  "high_risk_area_m2",
  "overlapping_heritage_count",
  "limitations",
  "notice",
];

describe("내보내는 파일의 모양", () => {
  it("FeatureCollection이고 crs를 넣지 않는다", () => {
    const file = written({ zone: zone(), analysis: null }, { zone: zone({ id: "z-2", name: "구역 2" }), analysis: null });

    expect(file).toMatchObject({ type: "FeatureCollection" });
    expect(Object.keys(file)).toEqual(["type", "features"]);
    expect(file.features.map((item) => [item.type, item.properties["name"], item.geometry.type])).toEqual([
      ["Feature", "구역 1", "Polygon"],
      ["Feature", "구역 2", "Polygon"],
    ]);
  });

  /** 양수면 시계 반대 방향 */
  const winding = (ring: number[][]) => {
    let doubled = 0;
    for (let index = 1; index < ring.length; index += 1) {
      doubled += (ring[index - 1]![0]! - ring[0]![0]!) * (ring[index]![1]! - ring[0]![1]!) -
        (ring[index]![0]! - ring[0]![0]!) * (ring[index - 1]![1]! - ring[0]![1]!);
    }
    return Math.sign(doubled);
  };

  it("바깥 고리는 시계 반대 방향, 구멍은 시계 방향으로 적고 점은 그대로다", () => {
    const outer: [number, number][] = [[129.3, 35.9], [129.3, 35.902], [129.303, 35.902], [129.303, 35.9], [129.3, 35.9]]; // 시계 방향
    const hole: [number, number][] = [[129.301, 35.9005], [129.302, 35.9005], [129.302, 35.9015], [129.301, 35.9015], [129.301, 35.9005]]; // 반대 방향
    const geometry: PolygonGeometry = { type: "Polygon", coordinates: [outer, hole] };

    const { coordinates } = single({ geometry }).geometry;

    expect(winding(coordinates[0]!)).toBe(1);
    expect(winding(coordinates[1]!)).toBe(-1);
    expect(coordinates[0]).toEqual([...outer].reverse());
    expect(coordinates[1]).toEqual([...hole].reverse());
    // 이미 맞는 방향이면 건드리지 않는다.
    expect(single({ geometry: SQUARE }).geometry.coordinates).toEqual(SQUARE.coordinates);
  });

  it("아주 작은 고리도 방향을 가린다", () => {
    const tiny: [number, number][] = [[129.3, 35.9], [129.3, 35.90000001], [129.30000001, 35.90000001], [129.3, 35.9]];
    const geometry: PolygonGeometry = { type: "Polygon", coordinates: [tiny] };

    expect(winding(single({ geometry }).geometry.coordinates[0]!)).toBe(1);
  });

  it("좌표는 소수 8자리다", () => {
    const geometry: PolygonGeometry = {
      type: "Polygon",
      coordinates: [[[129.3000000001, 35.9], [129.303, 35.9], [129.303, 35.9020000004], [129.3000000001, 35.9]]],
    };

    expect(single({ geometry }).geometry.coordinates[0]![0]).toEqual([129.3, 35.9]);
  });
});

describe("속성", () => {
  it("결과가 없으면 조건만 적고, 결과 항목은 아예 없다", () => {
    const { properties } = single({ form: form({ developmentType: "housing", buildingArea: "12,000" }) });

    expect(Object.keys(properties)).toEqual(ALWAYS);
    expect(properties).toEqual({
      name: "구역 1",
      source: "CHIGIS",
      development_type: "housing",
      building_area_m2: 12_000,
      infrastructure_area_m2: null,
      floors_above: null,
      floors_below: null,
      excavation_depth_m: null,
      buffer_m: 500,
    });
  });

  it("결과가 있으면 서버가 준 값을 그대로 넣는다", () => {
    const analysis = makeZoneAnalysis({ limitations: ["첫 문장입니다.", "둘째 문장입니다."] });

    const { properties } = single({ form: form({ developmentType: "road", buffer: "300" }) }, analysis);

    expect(Object.keys(properties)).toEqual([...ALWAYS, ...RESULT_ONLY]);
    expect(properties).toMatchObject({
      development_type: "road",
      buffer_m: 300,
      analysis_id: "R1-0000000000",
      model_version: "risk-1.0",
      data_status: "simulated",
      analyzed_at: "2026-12-26T03:00:00Z",
      area_m2: 52_340.5,
      analyzed_area_m2: 51_000,
      risk_mean: 71.2,
      risk_max: 93.4,
      confidence_mean: 58,
      confidence_min: 51,
      uncertainty_mean: 14,
      uncertainty_max: 22,
      high_risk_area_m2: 21_000,
      overlapping_heritage_count: 1,
      limitations: "첫 문장입니다. 둘째 문장입니다.",
      notice: EXPORT_NOTICE,
    });
  });

  it("겹치는 유산은 항목이 아니라 유산의 수다. 지정구역과 보호구역이 함께 겹쳐도 하나다", () => {
    const [entry] = makeZoneAnalysis().heritage.overlaps;
    const overlaps = [
      { ...entry!, code: "00000000000000001", zone: "designated" as const },
      { ...entry!, code: "00000000000000001", zone: "protection" as const },
      { ...entry!, code: "00000000000000002", zone: "designated" as const },
    ];
    const analysis = makeZoneAnalysis({ heritage: { overlaps, nearby: [], nearest: null } });

    expect(single({}, analysis).properties["overlapping_heritage_count"]).toBe(2);
  });

  it("값이 0인 결과는 0으로 넣는다", () => {
    const analysis = makeZoneAnalysis({
      impact: { ...makeZoneAnalysis().impact, high_risk_area_m2: 0 },
      heritage: { overlaps: [], nearby: [], nearest: null },
    });

    expect(single({}, analysis).properties).toMatchObject({ high_risk_area_m2: 0, overlapping_heritage_count: 0 });
  });

  it("QGIS 속성표에서 읽히게 한 단계로만 둔다(목록이나 묶음이 없다)", () => {
    const { properties } = single({}, makeZoneAnalysis());

    for (const [key, value] of Object.entries(properties)) {
      expect(value === null || typeof value === "string" || typeof value === "number", key).toBe(true);
    }
  });

  it("세 지표를 합친 값을 만들지 않는다", () => {
    const keys = Object.keys(single({}, makeZoneAnalysis()).properties);

    expect(keys.filter((key) => /score|index|total|overall|combined/i.test(key))).toEqual([]);
  });

  it("올바르지 않은 조건은 비워 두고 그 사실을 알린다. 비운 주변 거리는 기본값이다", () => {
    const item = {
      zone: zone({ form: form({ buildingArea: "-1", floorsAbove: "abc", excavationDepth: "8", buffer: "" }) }),
      analysis: null,
    };

    const file = buildZoneFile([item]);

    expect(file.blanked).toBe(true);
    expect((JSON.parse(file.text) as Written).features[0]!.properties).toMatchObject({
      development_type: null,
      building_area_m2: null,
      floors_above: null,
      excavation_depth_m: 8,
      buffer_m: 500,
    });
  });

  it("개발 유형을 고르지 않은 것만으로는 비워 두었다고 하지 않는다", () => {
    expect(buildZoneFile([{ zone: zone(), analysis: null }]).blanked).toBe(false);
  });

  it("범위를 벗어난 주변 거리는 null로 적는다", () => {
    const file = buildZoneFile([{ zone: zone({ form: form({ buffer: "50" }) }), analysis: null }]);

    expect(file.blanked).toBe(true);
    expect((JSON.parse(file.text) as Written).features[0]!.properties["buffer_m"]).toBeNull();
  });
});

describe("내보낸 파일을 다시 가져오기", () => {
  const holed: PolygonGeometry = {
    type: "Polygon",
    coordinates: [
      SQUARE.coordinates[0]!,
      [[129.301, 35.9005], [129.301, 35.9015], [129.302, 35.9015], [129.302, 35.9005], [129.301, 35.9005]],
    ],
  };
  const zones = [
    zone({
      name: "부지 가나다 '\"\\",
      geometry: holed,
      form: form({ developmentType: "public", buildingArea: "12,000", floorsAbove: "3", excavationDepth: "0", buffer: "700" }),
    }),
    zone({ id: "z-2", name: "조건 없음", form: form({ buffer: "" }) }),
  ];

  const back = () => {
    const { text } = buildZoneFile(zones.map((item) => ({ zone: item, analysis: makeZoneAnalysis() })));
    const outcome = readGeoJson(text, BOUNDS);
    if (!outcome.ok) throw new Error(outcome.problem.kind);
    return outcome.candidates;
  };

  it("이름, 모양(소수 8자리), 조건이 같다", () => {
    const candidates = back();

    expect(candidates.map((item) => item.name)).toEqual(zones.map((item) => item.name));
    expect(candidates.map((item) => item.geometry)).toEqual(zones.map((item) => item.geometry));
    for (const [index, item] of candidates.entries()) {
      expect(item.formDropped).toBe(false);
      // 조건은 "12,000"이 "12000"이 되는 것처럼 글자는 달라도 보내는 값이 같아야 한다.
      const before = zones[index]!;
      const restored = { name: before.name, geometry: before.geometry, form: { ...item.form!, developmentType: "housing" as const } };
      const original = { ...before, form: { ...before.form, developmentType: "housing" as const } };
      expect(buildZoneRequest(restored)).toEqual(buildZoneRequest(original));
      expect(item.form!.developmentType).toBe(before.form.developmentType);
    }
  });
});

describe("파일 이름", () => {
  it("날짜만 넣는다(한국 시간)", () => {
    expect(exportFileName(new Date("2026-12-25T03:00:00Z"))).toBe("chigis-zones-2026-12-25.geojson");
    expect(exportFileName(new Date("2026-12-24T15:00:00Z"))).toBe("chigis-zones-2026-12-25.geojson");
    expect(exportFileName(new Date("2026-12-24T14:59:59Z"))).toBe("chigis-zones-2026-12-24.geojson");
    expect(exportFileName(new Date("2027-01-02T00:00:00Z"))).toBe("chigis-zones-2027-01-02.geojson");
  });
});

describe("두 언어의 파일", () => {
  afterEach(() => setLanguage("ko"));

  it.each<[Language, string]>([
    ["ko", exportFileKo.notice],
    ["en", exportFileEn.notice],
  ])("%s 화면에서 내보낸 파일은 그 언어의 안내를 담고, 어느 화면에서나 조건까지 읽는다", (language, notice) => {
    setLanguage(language);

    const { text } = buildZoneFile([
      { zone: zone({ name: "Zone 1", form: form({ developmentType: "housing" }) }), analysis: makeZoneAnalysis() },
    ]);

    expect((JSON.parse(text) as Written).features[0]!.properties["notice"]).toBe(notice);
    for (const reading of ["ko", "en"] as const) {
      setLanguage(reading);
      expect(readGeoJson(text, BOUNDS)).toMatchObject({
        ok: true,
        candidates: [{ name: "Zone 1", problem: null, form: { developmentType: "housing" }, formDropped: false }],
      });
    }
  });
});

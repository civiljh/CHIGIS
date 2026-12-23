import { describe, expect, it } from "vitest";
import type { PolygonGeometry, ZoneRequest } from "@/lib/api";
import { emptyConditionForm, type ConditionForm } from "@/lib/zone/conditions";
import { buildZoneRequest, isResultCurrent, sameAnalysisInput, type RequestSource } from "@/lib/zone/request";

const geometry: PolygonGeometry = {
  type: "Polygon",
  coordinates: [
    [
      [129.2, 35.8],
      [129.201, 35.8],
      [129.201, 35.801],
      [129.2, 35.8],
    ],
  ],
};

const source = (overrides: Partial<ConditionForm> = {}, more: Partial<RequestSource> = {}): RequestSource => ({
  name: "구역 1",
  geometry,
  form: { ...emptyConditionForm(), developmentType: "road", ...overrides },
  ...more,
});

function built(zone: RequestSource): ZoneRequest {
  const result = buildZoneRequest(zone);
  if (!result.ok) throw new Error("요청을 만들지 못했다");
  return result.request;
}

describe("분석 요청 만들기", () => {
  it("문서의 항목만 담는다", () => {
    expect(built(source({ buildingArea: "1,200", buffer: "" }))).toEqual({
      name: "구역 1",
      geometry,
      buffer_m: 500,
      conditions: {
        development_type: "road",
        building_area_m2: 1200,
        infrastructure_area_m2: null,
        floors_above: null,
        floors_below: null,
        excavation_depth_m: null,
      },
    });
  });

  it("도형에 문서에 없는 항목이나 높이 값이 있어도 보내지 않는다(서버는 모르는 항목을 거부한다)", () => {
    const extra = {
      type: "Polygon",
      bbox: [129.2, 35.8, 129.201, 35.801],
      coordinates: [
        [
          [129.2, 35.8, 12],
          [129.201, 35.8, 12],
          [129.201, 35.801, 12],
          [129.2, 35.8, 12],
        ],
      ],
    } as unknown as PolygonGeometry;

    const request = built(source({}, { geometry: extra }));

    expect(request.geometry).toEqual(geometry);
    expect(Object.keys(request.geometry)).toEqual(["type", "coordinates"]);
  });

  it("입력에 오류가 있으면 만들지 않고 칸별 오류를 준다", () => {
    expect(buildZoneRequest(source({ developmentType: "" }))).toEqual({
      ok: false,
      errors: { developmentType: "개발 유형을 골라 주세요." },
    });
  });
});

describe("결과가 오래됐는지", () => {
  const sent = built(source({ buildingArea: "12000" }));

  it("이름만 바꾸면 그대로다", () => {
    expect(isResultCurrent(source({ buildingArea: "12000" }, { name: "새 이름" }), sent)).toBe(true);
  });

  it("같은 값을 다르게 적어도 그대로다", () => {
    expect(isResultCurrent(source({ buildingArea: " 12,000 ", buffer: "" }), sent)).toBe(true);
  });

  it.each<[string, Partial<ConditionForm>]>([
    ["주변 거리", { buffer: "600" }],
    ["개발 유형", { developmentType: "energy" }],
    ["건축면적", { buildingArea: "12001" }],
    ["건축면적을 비움", { buildingArea: "" }],
    ["도로 면적", { infrastructureArea: "0" }],
    ["지상 층수", { floorsAbove: "3" }],
    ["지하 층수", { floorsBelow: "1" }],
    ["굴착 깊이", { excavationDepth: "2" }],
    ["입력 오류", { buildingArea: "-1" }],
  ])("%s가 바뀌면 오래된 결과다", (_, change) => {
    expect(isResultCurrent(source({ buildingArea: "12000", ...change }), sent)).toBe(false);
  });

  it("도형이 바뀌면 오래된 결과다", () => {
    const moved: PolygonGeometry = {
      type: "Polygon",
      coordinates: [
        [
          [129.2, 35.8],
          [129.2011, 35.8],
          [129.201, 35.801],
          [129.2, 35.8],
        ],
      ],
    };

    expect(isResultCurrent(source({ buildingArea: "12000" }, { geometry: moved }), sent)).toBe(false);
  });

  it("비교에 이름을 넣지 않는다", () => {
    expect(sameAnalysisInput(sent, { ...sent, name: "다른 이름" })).toBe(true);
  });
});

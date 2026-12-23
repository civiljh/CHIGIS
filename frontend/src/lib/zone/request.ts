/**
 * 분석 요청을 만든다. 보낼 때와 "결과가 오래됐는지" 판단할 때 같은 함수를 써서
 * 두 곳의 읽는 방식이 어긋나지 않게 한다.
 */
import type { PolygonGeometry, ZoneRequest } from "@/lib/api";
import { parseConditions, type ConditionForm, type FieldErrors } from "./conditions";

export interface RequestSource {
  name: string;
  geometry: PolygonGeometry;
  form: ConditionForm;
}

export type BuiltRequest = { ok: true; request: ZoneRequest } | { ok: false; errors: FieldErrors };

/** 서버는 모르는 항목을 거부하고 좌표는 [경도, 위도] 두 값만 받으므로 필요한 값만 새로 만든다. */
function cleanGeometry({ coordinates }: PolygonGeometry): PolygonGeometry {
  return {
    type: "Polygon",
    coordinates: coordinates.map((ring) => ring.map(([lon, lat]) => [lon, lat] as const)),
  };
}

export function buildZoneRequest(source: RequestSource): BuiltRequest {
  const parsed = parseConditions(source.form);
  if (!parsed.ok) return { ok: false, errors: parsed.errors };
  return {
    ok: true,
    request: {
      name: source.name,
      geometry: cleanGeometry(source.geometry),
      buffer_m: parsed.buffer,
      conditions: parsed.conditions,
    },
  };
}

/** 보내는 좌표가 같은지. 화면에서 서버의 면적·둘레를 그대로 써도 되는지 판단한다. */
export function sameGeometry(a: PolygonGeometry, b: PolygonGeometry): boolean {
  return JSON.stringify(cleanGeometry(a).coordinates) === JSON.stringify(cleanGeometry(b).coordinates);
}

/** 분석 결과를 바꾸는 값(도형, 주변 거리, 조건)만 담는다. 이름은 넣지 않는다. */
function analysisKey({ geometry, buffer_m, conditions }: ZoneRequest): string {
  return JSON.stringify([
    geometry.coordinates,
    buffer_m,
    conditions.development_type,
    conditions.building_area_m2,
    conditions.infrastructure_area_m2,
    conditions.floors_above,
    conditions.floors_below,
    conditions.excavation_depth_m,
  ]);
}

export function sameAnalysisInput(a: ZoneRequest, b: ZoneRequest): boolean {
  return analysisKey(a) === analysisKey(b);
}

/** 지금 값으로 요청을 만들 수 없으면 결과는 오래된 것이다. */
export function isResultCurrent(source: RequestSource, sent: ZoneRequest): boolean {
  const built = buildZoneRequest(source);
  return built.ok && sameAnalysisInput(built.request, sent);
}

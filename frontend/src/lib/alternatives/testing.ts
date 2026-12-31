/** 시험에서 쓰는 비교 계획. 좌표와 이름은 지어낸 것이다. */
import type { AlternativeAnalysis, PolygonGeometry } from "@/lib/api";
import { emptyConditionForm, type ConditionForm } from "@/lib/zone/conditions";
import { makeAlternativeAnalysis, type AlternativeFixtureOptions } from "@/test-utils/api-fixtures";
import { digestOf } from "./digest";
import { buildAlternative } from "./input";
import type { Alternative, Plan, PlanZone } from "./model";

/** 왼쪽 아래 점이 (lon, lat)인 작은 네모. `corners`가 4보다 크면 왼쪽 변에 점을 더한다. */
export function square(lon = 129.3, lat = 35.9, size = 0.002, corners = 4): PolygonGeometry {
  const ring: [number, number][] = [
    [lon, lat],
    [lon + size, lat],
    [lon + size, lat + size],
    [lon, lat + size],
  ];
  for (let index = 1; index <= corners - 4; index += 1) {
    ring.push([lon, lat + size - (size * index) / (corners - 3)]);
  }
  ring.push([lon, lat]);
  return { type: "Polygon", coordinates: [ring] };
}

export function form(overrides: Partial<ConditionForm> = {}): ConditionForm {
  return { ...emptyConditionForm(), developmentType: "housing", ...overrides };
}

export function planZone(order: number, overrides: Partial<PlanZone> = {}): PlanZone {
  return {
    id: `z-${order}`,
    name: `시험 구역 ${order}`,
    geometry: square(129.3 + order * 0.01),
    form: form(),
    ...overrides,
  };
}

export function alternative(id: string, overrides: Partial<Alternative> = {}): Alternative {
  return { id, name: `대안 ${id}`, buffer: "500", zones: [planZone(1), planZone(2)], result: null, ...overrides };
}

/**
 * 지금 입력으로 분석한 결과를 담는다. 값은 `makeAlternativeAnalysis`의 것이고 `change`로 바꾼다.
 */
export function analyzed(
  source: Alternative,
  change: Partial<AlternativeAnalysis> = {},
  options: AlternativeFixtureOptions = {},
): Alternative {
  const built = buildAlternative(source);
  if (!built.ok) throw new Error("시험 대안의 입력이 올바르지 않습니다.");
  const zoneNames = source.zones.map((zone) => zone.name);
  const response = makeAlternativeAnalysis(change, { name: source.name, zoneNames, ...options });
  return { ...source, result: { input: built.input, digest: digestOf(response, options.language ?? "ko") } };
}

export function plan(overrides: Partial<Plan> = {}): Plan {
  const alternatives = overrides.alternatives ?? [alternative("A"), alternative("B")];
  return {
    id: "p-test",
    name: "시험 계획",
    memo: "",
    baselineId: alternatives[0]?.id ?? null,
    alternatives,
    versions: [],
    createdAt: "2026-12-31T00:00:00.000Z",
    updatedAt: "2026-12-31T00:00:00.000Z",
    ...overrides,
  };
}

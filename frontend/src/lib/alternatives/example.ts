/**
 * 예시 계획(가상). 구역을 그리지 않은 사람도 비교표를 볼 수 있게, 실제 개발 계획과 관계없는 자리와 조건을 지어내어
 * 만든다. 이름과 메모는 만들 때의 언어로 적고 그 뒤에는 보통 이름처럼 둔다. 분석 결과는 담지 않는다(지금의 분석
 * 자료로 계산한다). 만든 시각과 번호는 받아서 쓴다.
 */
import { emptyConditionForm } from "@/lib/zone/conditions";
import { rectangleAround } from "@/lib/zone/geometry";
import { alternativeMessages } from "./messages";
import type { Alternative, Plan, PlanZone } from "./model";

export type ExampleIdKind = "plan" | "alternative" | "zone";

/** 지어낸 구역의 자리, 크기(m), 조건(개발 유형은 모두 주택이고 층수는 비운다) */
const ZONES = {
  first: {
    center: { lon: 129.28083, lat: 35.72226 },
    width: 450,
    height: 350,
    buildingArea: "18000",
    infrastructureArea: "9000",
    excavationDepth: "8",
  },
  second: {
    center: { lon: 129.2778, lat: 35.7304 },
    width: 400,
    height: 300,
    buildingArea: "12000",
    infrastructureArea: "6000",
    excavationDepth: "6",
  },
  moved: {
    center: { lon: 129.271, lat: 35.7267 },
    width: 400,
    height: 300,
    buildingArea: "12000",
    infrastructureArea: "6000",
    excavationDepth: "6",
  },
} as const;

/** 대안 셋: 두 구역을 함께(기준안), 구역 2를 옮긴 안, 구역 1만. 주변 거리는 모두 500m다. */
export function examplePlan(newId: (kind: ExampleIdKind) => string, now: Date): Plan {
  const words = alternativeMessages.example;
  // 구역 번호는 대안마다 새로 둔다(지도의 구역을 복사해 담을 때와 같다).
  const zone = (name: string, { center, width, height, ...conditions }: (typeof ZONES)[keyof typeof ZONES]): PlanZone => ({
    id: newId("zone"),
    name,
    geometry: rectangleAround(center, width, height),
    form: { ...emptyConditionForm(), developmentType: "housing", ...conditions },
  });
  const alternative = (name: string, zones: readonly PlanZone[]): Alternative => ({
    id: newId("alternative"),
    name,
    buffer: "500",
    zones,
    result: null,
  });
  const baseline = alternative(words.both, [zone(words.zone1, ZONES.first), zone(words.zone2, ZONES.second)]);
  const at = now.toISOString();
  return {
    id: newId("plan"),
    name: words.planName,
    memo: words.memo,
    baselineId: baseline.id,
    alternatives: [
      baseline,
      alternative(words.moved, [zone(words.zone1, ZONES.first), zone(words.zone2Moved, ZONES.moved)]),
      alternative(words.onlyZone1, [zone(words.zone1, ZONES.first)]),
    ],
    versions: [],
    createdAt: at,
    updatedAt: at,
  };
}

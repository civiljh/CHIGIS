/**
 * 대안에서 분석 요청을 만들고, 저장해 둔 결과가 지금 입력과 지금 분석의 값인지 가린다.
 * 입력값을 읽는 방식은 구역 분석과 같다(`buildZoneRequest`). 주변 거리는 대안의 값을 쓴다.
 */
import type { AlternativeRequest, AlternativeZoneRequest, ZoneConditions } from "@/lib/api";
import { emptyConditionForm, parseConditions } from "@/lib/zone/conditions";
import { buildZoneRequest } from "@/lib/zone/request";
import type { Alternative, AlternativeInput } from "./model";

export type BuiltAlternative =
  | { ok: true; request: AlternativeRequest; input: AlternativeInput; buffer: number }
  | {
      ok: false;
      bufferInvalid: boolean;
      /** 조건에 빠지거나 틀린 것이 있는 구역 */
      zoneIds: readonly string[];
    };

export function buildAlternative(alternative: Pick<Alternative, "name" | "buffer" | "zones">): BuiltAlternative {
  let bufferInvalid = false;
  let buffer: number | undefined;
  const zoneIds: string[] = [];
  const zones: AlternativeZoneRequest[] = [];
  for (const zone of alternative.zones) {
    const form = { ...zone.form, buffer: alternative.buffer };
    const built = buildZoneRequest({ name: zone.name, geometry: zone.geometry, form });
    if (built.ok) {
      const { name, geometry, conditions } = built.request;
      buffer = built.request.buffer_m;
      zones.push({ name, geometry, conditions });
      continue;
    }
    const { buffer: bufferError, ...others } = built.errors;
    if (bufferError !== undefined) bufferInvalid = true;
    if (Object.keys(others).length > 0) zoneIds.push(zone.id);
  }
  // 구역이 없는 대안은 만들 수 없는 것으로 본다(화면은 마지막 구역을 빼지 못하게 한다).
  if (bufferInvalid || zoneIds.length > 0 || buffer === undefined) return { ok: false, bufferInvalid, zoneIds };
  return {
    ok: true,
    buffer,
    request: { name: alternative.name, buffer_m: buffer, zones },
    input: {
      buffer_m: buffer,
      // `buildZoneRequest`는 조건의 모든 칸을 채워 보낸다(빈칸은 null).
      zones: zones.map(({ geometry, conditions }) => ({ geometry, conditions: conditions as Required<ZoneConditions> })),
    },
  };
}

/** 주변 거리의 입력값을 구역 분석과 같은 규칙으로 읽는다. 틀리면 `null`, 비우면 기본값이다. */
export function parseBuffer(buffer: string): number | null {
  // 조건의 다른 칸은 문제가 없게 두고 주변 거리만 본다.
  const parsed = parseConditions({ ...emptyConditionForm(), developmentType: "other", buffer });
  return parsed.ok ? parsed.buffer : null;
}

/** 값만 순서대로 늘어놓아, 키의 순서나 `undefined`와 `null`의 차이에 흔들리지 않게 한다. */
function inputKey({ buffer_m, zones }: AlternativeInput): string {
  return JSON.stringify([
    buffer_m,
    zones.map(({ geometry, conditions }) => [
      geometry.coordinates,
      conditions.development_type,
      conditions.building_area_m2 ?? null,
      conditions.infrastructure_area_m2 ?? null,
      conditions.floors_above ?? null,
      conditions.floors_below ?? null,
      conditions.excavation_depth_m ?? null,
    ]),
  ]);
}

export function sameInput(a: AlternativeInput, b: AlternativeInput): boolean {
  return inputKey(a) === inputKey(b);
}

/**
 * none: 아직 분석하지 않음 · current: 지금 값 · edited: 고친 뒤 다시 분석하지 않음 ·
 * server: 서버의 분석이 바뀜 · invalid: 입력을 만들 수 없음(빠지거나 틀림)
 */
export type ResultState = "none" | "current" | "edited" | "server" | "invalid";

export function resultState(alternative: Alternative, analysisId: string): ResultState {
  const built = buildAlternative(alternative);
  if (!built.ok) return "invalid";
  const { result } = alternative;
  if (result === null) return "none";
  if (!sameInput(built.input, result.input)) return "edited";
  return result.digest.analysisId === analysisId ? "current" : "server";
}

/**
 * 분석 정보를 받기 전(`analysisId`가 `null`)에는 서버의 분석이 바뀌었는지 알 수 없다. 그때 입력이 같은 결과는
 * `unknown`이다.
 */
export function knownState(alternative: Alternative, analysisId: string | null): ResultState | "unknown" {
  if (analysisId !== null) return resultState(alternative, analysisId);
  const state = resultState(alternative, alternative.result?.digest.analysisId ?? "");
  return state === "current" ? "unknown" : state;
}

/** "분석" 단추가 보낼 대안인지. 입력을 만들 수 없는 것은 보내지 않는다. */
export function needsAnalysis(alternative: Alternative, analysisId: string): boolean {
  const state = resultState(alternative, analysisId);
  return state === "none" || state === "edited" || state === "server";
}

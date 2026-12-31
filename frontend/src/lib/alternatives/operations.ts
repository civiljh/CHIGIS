/**
 * 계획을 고치는 순수 함수. 받은 계획은 바꾸지 않고 새 객체를 돌려준다. `updatedAt`은 저장하는 쪽이 적는다.
 */
import { newZoneId, type ZoneRecord } from "@/lib/zone/record";
import { alternativeMessages } from "./messages";
import {
  MAX_ALTERNATIVES,
  MAX_VERSIONS,
  type Alternative,
  type Plan,
  type PlanVersion,
  type PlanZone,
} from "./model";

export function newId(prefix: "p" | "a" | "v"): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

/** 두 언어의 기본 이름에서 번호나 글자를 뽑는다. */
const used = (names: readonly string[], pattern: RegExp) =>
  names.flatMap((name) => pattern.exec(name)?.[1] ?? []);

/** "대안 A"(영어 "Alternative A")부터 쓰지 않은 글자 */
export function nextAlternativeName(alternatives: readonly { name: string }[]): string {
  const taken = new Set(used(alternatives.map((item) => item.name), /^(?:대안|Alternative) ([A-Z])$/));
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  const free = [...letters].find((letter) => !taken.has(letter));
  return alternativeMessages.names.alternative(free ?? String(alternatives.length + 1));
}

const nextNumber = (names: readonly string[], pattern: RegExp) =>
  Math.max(0, ...used(names, pattern).map(Number)) + 1;

/** "계획 1"(영어 "Plan 1")부터. 지운 번호를 곧바로 다시 쓰지 않는다. */
export function nextPlanName(plans: readonly { name: string }[]): string {
  return alternativeMessages.names.plan(nextNumber(plans.map((p) => p.name), /^(?:계획|Plan) (\d+)$/));
}

export function nextVersionName(versions: readonly { name: string }[]): string {
  return alternativeMessages.names.version(nextNumber(versions.map((v) => v.name), /^(?:버전|Version) (\d+)$/));
}

/** 지도의 구역을 복사한다. 지도에서 고치거나 지워도 바뀌지 않아야 하고, 번호는 대안 안에서 겹치지 않아야 한다. */
export function planZoneOf(zone: ZoneRecord): PlanZone {
  return { id: newZoneId(), name: zone.name, geometry: structuredClone(zone.geometry), form: { ...zone.form } };
}

/** 주변 거리는 대안마다 하나라, 첫 구역의 것을 쓴다. */
export function createAlternative(zones: readonly ZoneRecord[], name: string): Alternative {
  return {
    id: newId("a"),
    name,
    buffer: zones[0]?.form.buffer ?? "",
    zones: zones.map(planZoneOf),
    result: null,
  };
}

export function createPlan(name: string, alternative: Alternative, now: Date): Plan {
  const at = now.toISOString();
  return {
    id: newId("p"),
    name,
    memo: "",
    baselineId: alternative.id,
    alternatives: [alternative],
    versions: [],
    createdAt: at,
    updatedAt: at,
  };
}

export function addAlternative(plan: Plan, alternative: Alternative): Plan {
  if (plan.alternatives.length >= MAX_ALTERNATIVES) return plan;
  return {
    ...plan,
    baselineId: plan.baselineId ?? alternative.id,
    alternatives: [...plan.alternatives, alternative],
  };
}

/** 입력이 같으므로 결과도 함께 복사한다. 원래 대안 바로 뒤에 둔다. */
export function duplicateAlternative(plan: Plan, id: string, name: string): { plan: Plan; id: string | null } {
  const index = plan.alternatives.findIndex((item) => item.id === id);
  if (index < 0 || plan.alternatives.length >= MAX_ALTERNATIVES) return { plan, id: null };
  const copy = { ...structuredClone(plan.alternatives[index]!), id: newId("a"), name };
  const alternatives = [...plan.alternatives.slice(0, index + 1), copy, ...plan.alternatives.slice(index + 1)];
  return { plan: { ...plan, alternatives }, id: copy.id };
}

export function updateAlternative(plan: Plan, id: string, change: (alternative: Alternative) => Alternative): Plan {
  if (!plan.alternatives.some((item) => item.id === id)) return plan;
  return { ...plan, alternatives: plan.alternatives.map((item) => (item.id === id ? change(item) : item)) };
}

/** 기준안을 지우면 첫 대안이 기준안이 된다. */
export function removeAlternative(plan: Plan, id: string): Plan {
  const alternatives = plan.alternatives.filter((item) => item.id !== id);
  const baselineId = plan.baselineId === id ? (alternatives[0]?.id ?? null) : plan.baselineId;
  return { ...plan, alternatives, baselineId };
}

export function setBaseline(plan: Plan, id: string): Plan {
  return plan.alternatives.some((item) => item.id === id) ? { ...plan, baselineId: id } : plan;
}

/** 가장 먼저 남긴 버전 */
export function oldestVersion(versions: readonly PlanVersion[]): PlanVersion | undefined {
  return [...versions].sort((a, b) => a.savedAt.localeCompare(b.savedAt))[0];
}

export interface VersionOptions {
  name: string;
  now: Date;
  /** 지금 값인 대안. 나머지는 결과 없이 남긴다. */
  current: ReadonlySet<string>;
}

/** 스물이 차 있으면 가장 오래된 것을 지우고 남긴다(묻는 것은 화면이 한다). */
export function saveVersion(plan: Plan, { name, now, current }: VersionOptions): Plan {
  const oldest = plan.versions.length >= MAX_VERSIONS ? oldestVersion(plan.versions) : undefined;
  const kept = plan.versions.filter((version) => version !== oldest);
  const alternatives = plan.alternatives.map((item) => (current.has(item.id) ? item : { ...item, result: null }));
  const version: PlanVersion = {
    id: newId("v"),
    name,
    savedAt: now.toISOString(),
    fromFile: false,
    baselineId: plan.baselineId,
    alternatives: structuredClone(alternatives),
  };
  return { ...plan, versions: [...kept, version] };
}

/** 지금 대안을 버전의 대안으로 바꾼다. 파일에서 온 기록의 결과는 믿지 않고 다시 분석하게 한다. */
export function restoreVersion(plan: Plan, versionId: string): Plan {
  const version = plan.versions.find((item) => item.id === versionId);
  if (!version) return plan;
  const alternatives = structuredClone(version.alternatives).map((item) =>
    version.fromFile ? { ...item, result: null } : item,
  );
  return { ...plan, alternatives, baselineId: version.baselineId };
}

/**
 * 파일에서 읽은 계획을 새 계획으로 만든다. 번호는 모두 새로 매기고(같은 파일을 두 번 불러와도 따로 있다),
 * 지금 대안의 결과는 버리며 버전의 결과는 파일의 기록으로 표시한다.
 */
export function asImported(plan: Plan, now: Date): Plan {
  const renamed = new Map<string, string>();
  const rename = (id: string) => {
    let next = renamed.get(id);
    if (next === undefined) {
      next = newId("a");
      renamed.set(id, next);
    }
    return next;
  };
  const alternatives = plan.alternatives.map((item) => ({ ...item, id: rename(item.id), result: null }));
  const versions = plan.versions.map((version) => ({
    ...version,
    id: newId("v"),
    fromFile: true,
    baselineId: version.baselineId === null ? null : rename(version.baselineId),
    alternatives: version.alternatives.map((item) => ({ ...item, id: rename(item.id) })),
  }));
  const at = now.toISOString();
  return {
    ...plan,
    id: newId("p"),
    baselineId: plan.baselineId === null ? null : rename(plan.baselineId),
    alternatives,
    versions,
    createdAt: at,
    updatedAt: at,
  };
}

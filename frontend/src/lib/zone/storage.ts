/**
 * 구역(도형, 이름, 조건, 주변 거리)을 이 브라우저에 저장한다. 분석 결과는 저장하지 않는다.
 * 읽은 값은 형식을 확인한다. 깨진 항목만 버리고 나머지는 살린다.
 */
import type { PolygonGeometry } from "@/lib/api";
import { emptyConditionForm, isDevelopmentType, type ConditionField, type ConditionForm } from "./conditions";
import { MAX_ZONES, isValidName, type ZoneRecord } from "./record";

export const STORAGE_KEY = "chigis.zones.v1";
const MAX_VERTICES = 2000;
const MAX_ID_LENGTH = 64;
const MAX_FIELD_LENGTH = 40;

export type ZoneStorage = Pick<Storage, "getItem" | "setItem">;

export interface LoadedZones {
  zones: ZoneRecord[];
  /** 읽지 못해 버린 것이 있음 */
  lost: boolean;
  /** 저장소를 쓸 수 있는지(차단되어 있으면 false) */
  available: boolean;
}

/** `window.localStorage`는 막혀 있으면 접근하는 것만으로 예외를 낸다. */
export function browserStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

type Position = [number, number];

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isCoordinate = (value: unknown, limit: number): value is number =>
  typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= limit;

function readPosition(value: unknown): Position | null {
  if (!Array.isArray(value) || !isCoordinate(value[0], 180) || !isCoordinate(value[1], 90)) return null;
  return [value[0], value[1]];
}

function readRing(value: unknown): Position[] | null {
  if (!Array.isArray(value) || value.length < 4) return null;
  const ring: Position[] = [];
  for (const item of value) {
    const position = readPosition(item);
    if (position === null) return null;
    ring.push(position);
  }
  const first = ring[0]!;
  const last = ring.at(-1)!;
  return first[0] === last[0] && first[1] === last[1] ? ring : null;
}

/** 저장해 둔 도형을 읽는다. 개발 대안의 저장과 파일도 같은 규칙으로 읽는다. */
export function readGeometry(value: unknown): PolygonGeometry | null {
  if (!isRecord(value) || value["type"] !== "Polygon") return null;
  const source = value["coordinates"];
  if (!Array.isArray(source) || source.length === 0) return null;
  const rings: Position[][] = [];
  let vertices = 0;
  for (const item of source) {
    const ring = readRing(item);
    if (ring === null) return null;
    vertices += ring.length - 1;
    rings.push(ring);
  }
  return vertices <= MAX_VERTICES ? { type: "Polygon", coordinates: rings } : null;
}

/** 저장해 둔 조건 입력값을 읽는다. 빠지거나 틀린 칸은 비우고 `repaired`로 알린다. */
export function readForm(value: unknown): { form: ConditionForm; repaired: boolean } {
  const form = emptyConditionForm();
  if (!isRecord(value)) return { form, repaired: true };
  const writable: Record<ConditionField, string> = form;
  let repaired = false;
  for (const field of Object.keys(form) as ConditionField[]) {
    const raw = value[field];
    const usable =
      typeof raw === "string" &&
      raw.length <= MAX_FIELD_LENGTH &&
      (field !== "developmentType" || raw === "" || isDevelopmentType(raw));
    if (usable) writable[field] = raw;
    else repaired = true;
  }
  return { form, repaired };
}

function readZone(value: unknown): { zone: ZoneRecord; repaired: boolean } | null {
  if (!isRecord(value)) return null;
  const { id, name } = value;
  if (typeof id !== "string" || id === "" || id.length > MAX_ID_LENGTH) return null;
  if (typeof name !== "string" || !isValidName(name)) return null;
  const geometry = readGeometry(value["geometry"]);
  if (geometry === null) return null;
  const { form, repaired } = readForm(value["form"]);
  return { zone: { id, name, geometry, form }, repaired };
}

function parseDocument(raw: string): unknown[] | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(parsed) || parsed["version"] !== 1) return null;
  const zones = parsed["zones"];
  return Array.isArray(zones) ? zones : null;
}

export function loadZones(storage: ZoneStorage | null): LoadedZones {
  const unavailable = { zones: [], lost: false, available: false };
  if (storage === null) return unavailable;
  let raw: string | null;
  try {
    raw = storage.getItem(STORAGE_KEY);
  } catch {
    return unavailable;
  }
  if (raw === null) return { zones: [], lost: false, available: true };

  const items = parseDocument(raw);
  if (items === null) return { zones: [], lost: true, available: true };

  const zones: ZoneRecord[] = [];
  const ids = new Set<string>();
  let lost = false;
  for (const item of items) {
    const read = readZone(item);
    if (read === null || ids.has(read.zone.id) || zones.length >= MAX_ZONES) {
      lost = true;
      continue;
    }
    lost ||= read.repaired;
    ids.add(read.zone.id);
    zones.push(read.zone);
  }
  return { zones, lost, available: true };
}

export function saveZones(storage: ZoneStorage | null, zones: readonly ZoneRecord[]): boolean {
  if (storage === null) return false;
  // 정해진 항목만 적는다. 다른 값이 섞여 들어와도 저장하지 않는다.
  const kept = zones.map(({ id, name, geometry, form }) => ({ id, name, geometry, form }));
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify({ version: 1, zones: kept }));
    return true;
  } catch {
    return false;
  }
}

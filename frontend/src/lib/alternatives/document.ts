/**
 * 저장하는 글과 내려받는 파일의 모양. 두 곳이 같은 함수로 쓰고 읽는다.
 *
 * `{"format":"chigis.plan","version":1,"exported_at":…,"plan":…,"shapes":[…]}`
 *
 * 구역의 도형은 `shapes`에 한 번만 담고 계획 안에서는 번호(`shape`)로 가리킨다. 버전이 많아도 같은 도형을
 * 거듭 담지 않으려는 것이며 좌표는 반올림하지 않는다. 읽을 때는 모든 값을 확인하고, 하나라도 틀리면
 * 고쳐 읽지 않고 거절한다(몇 번째 버전·대안·구역인지 알려 준다).
 */
import type { PolygonGeometry } from "@/lib/api";
import { heritageTypeKey } from "@/lib/api/check-common";
import { dateText, FormatError, list, nullable, num, object, oneOf, sized, text, type Check } from "@/lib/api/validate";
import { DEVELOPMENT_TYPES } from "@/lib/zone/conditions";
import { isValidName } from "@/lib/zone/record";
import { readForm, readGeometry } from "@/lib/zone/storage";
import {
  MAX_ALTERNATIVES,
  MAX_ALTERNATIVE_ZONES,
  MAX_MEMO_LENGTH,
  MAX_VERSIONS,
  type Alternative,
  type AlternativeInput,
  type Digest,
  type Plan,
  type PlanVersion,
  type PlanZone,
  type StoredResult,
} from "./model";

export const PLAN_FORMAT = "chigis.plan";
export const PLAN_FORMAT_VERSION = 1;
const MAX_ID_LENGTH = 64;
const MAX_FIELD_LENGTH = 40;

/** 어디가 틀렸는지(1부터). 해당하지 않으면 `null` */
export interface Place {
  version: number | null;
  alternative: number | null;
  zone: number | null;
}

export type DocumentFailure =
  | { reason: "notJson" | "notPlan" | "newer" }
  | { reason: "badShape" | "limits"; place: Place };

export type ReadDocument = { ok: true; plan: Plan } | ({ ok: false } & DocumentFailure);

/* ------------------------------------------------------------------ 쓰기 */

export function writeDocument(plan: Plan, exportedAt?: Date): string {
  const shapes: PolygonGeometry[] = [];
  const known = new Map<string, number>();
  const shapeOf = ({ coordinates }: PolygonGeometry): number => {
    const key = JSON.stringify(coordinates);
    let index = known.get(key);
    if (index === undefined) {
      index = shapes.push({ type: "Polygon", coordinates }) - 1;
      known.set(key, index);
    }
    return index;
  };
  const writeResult = (result: StoredResult | null) =>
    result && {
      input: {
        buffer_m: result.input.buffer_m,
        zones: result.input.zones.map(({ geometry, conditions }) => ({ shape: shapeOf(geometry), conditions })),
      },
      digest: result.digest,
    };
  const writeAlternative = ({ id, name, buffer, zones, result }: Alternative) => ({
    id,
    name,
    buffer,
    zones: zones.map((zone) => ({ id: zone.id, name: zone.name, shape: shapeOf(zone.geometry), form: zone.form })),
    result: writeResult(result),
  });
  const writeVersion = ({ id, name, savedAt, fromFile, baselineId, alternatives }: PlanVersion) => ({
    id,
    name,
    savedAt,
    fromFile,
    baselineId,
    alternatives: alternatives.map(writeAlternative),
  });
  const written = {
    id: plan.id,
    name: plan.name,
    memo: plan.memo,
    baselineId: plan.baselineId,
    alternatives: plan.alternatives.map(writeAlternative),
    versions: plan.versions.map(writeVersion),
    createdAt: plan.createdAt,
    updatedAt: plan.updatedAt,
  };
  const head = { format: PLAN_FORMAT, version: PLAN_FORMAT_VERSION };
  const stamped = exportedAt ? { ...head, exported_at: exportedAt.toISOString() } : head;
  return JSON.stringify({ ...stamped, plan: written, shapes });
}

/* ------------------------------------------------------------------ 읽기 */

class Rejected extends Error {
  constructor(
    readonly reason: "badShape" | "limits",
    readonly place: Place,
  ) {
    super(reason);
  }
}

function bad(place: Place): never {
  throw new Rejected("badShape", place);
}

function over(place: Place): never {
  throw new Rejected("limits", place);
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const record = (value: unknown, place: Place): Record<string, unknown> => (isRecord(value) ? value : bad(place));

const array = (value: unknown, place: Place): readonly unknown[] => (Array.isArray(value) ? value : bad(place));

/** `lib/api/validate`의 검사를 쓰고, 틀리면 이 문서의 위치로 바꿔 알린다. */
function checked<T>(check: Check<T>, value: unknown, place: Place): T {
  try {
    return check(value, "");
  } catch (error) {
    if (error instanceof FormatError) return bad(place);
    throw error;
  }
}

const readId = (value: unknown, place: Place): string =>
  typeof value === "string" && value !== "" && value.length <= MAX_ID_LENGTH ? value : bad(place);

function readName(value: unknown, place: Place): string {
  if (typeof value !== "string" || value.trim() === "") return bad(place);
  return isValidName(value) ? value : over(place);
}

/** 번호가 겹치면 고칠 대상을 가릴 수 없다. */
function uniqueIds(items: readonly { id: string }[], place: Place): void {
  if (new Set(items.map((item) => item.id)).size !== items.length) bad(place);
}

type ShapeAt = (value: unknown, place: Place) => PolygonGeometry;

/** 도형은 쓰이는 곳에서 읽는다. 그래야 틀린 도형이 몇 번째 구역의 것인지 알 수 있다. */
function shapeReader(shapes: readonly unknown[]): ShapeAt {
  const read = new Map<number, PolygonGeometry>();
  return (value, place) => {
    if (typeof value !== "number" || !Number.isInteger(value) || value < 0 || value >= shapes.length) return bad(place);
    let geometry = read.get(value);
    if (geometry === undefined) {
      geometry = readGeometry(shapes[value]) ?? bad(place);
      read.set(value, geometry);
    }
    return geometry;
  };
}

const share = object({ area: num, percent: num });
const shares = sized(5, share);

const digestShape: Check<Digest> = object({
  analysisId: text,
  dataStatus: oneOf("real", "simulated", "experimental", "unknown"),
  analyzedAt: dateText,
  lawCheckedOn: dateText,
  sourceIds: list(text),
  language: oneOf("ko", "en"),
  zoneCount: num,
  area: num,
  sumArea: num,
  overlapArea: num,
  analyzedArea: num,
  excludedArea: num,
  outsideArea: num,
  risk: object({ shares, mean: num, max: num }),
  confidence: object({ shares, mean: num, min: num }),
  uncertainty: object({ shares, mean: num, max: num }),
  types: list(object({ key: heritageTypeKey, name: text, mean: num, max: num })),
  heritage: object({
    overlaps: list(object({ code: text, name: text, zone: oneOf("designated", "protection") })),
    nearby: num,
    nearest: nullable(num),
  }),
  impact: object({
    excavationArea: num,
    zonesAssumed: num,
    volume: nullable(num),
    zonesWithoutDepth: num,
    highRiskArea: num,
    overlapMin: num,
    overlapMax: num,
  }),
  zoneHighShares: list(num),
  checks: list(object({ key: text, status: oneOf("may_apply", "not_indicated", "unknown"), title: text })),
  opinion: object({ key: text, text, zoneIndexes: list(num) }),
  warnings: list(object({ code: text, message: text })),
});

const conditionsShape = object({
  development_type: oneOf(...DEVELOPMENT_TYPES),
  building_area_m2: nullable(num),
  infrastructure_area_m2: nullable(num),
  floors_above: nullable(num),
  floors_below: nullable(num),
  excavation_depth_m: nullable(num),
});

function readInput(value: unknown, place: Place, shapeAt: ShapeAt): AlternativeInput {
  const { buffer_m, zones } = record(value, place);
  return {
    buffer_m: checked(num, buffer_m, place),
    zones: array(zones, place).map((item) => {
      const { shape, conditions } = record(item, place);
      const read = checked(conditionsShape, conditions, place);
      return {
        geometry: shapeAt(shape, place),
        conditions: {
          development_type: read.development_type,
          building_area_m2: read.building_area_m2,
          infrastructure_area_m2: read.infrastructure_area_m2,
          floors_above: read.floors_above,
          floors_below: read.floors_below,
          excavation_depth_m: read.excavation_depth_m,
        },
      };
    }),
  };
}

function readResult(value: unknown, place: Place, shapeAt: ShapeAt): StoredResult | null {
  if (value === null) return null;
  const { input: rawInput, digest: rawDigest } = record(value, place);
  const input = readInput(rawInput, place, shapeAt);
  const digest = checked(digestShape, rawDigest, place);
  // 표는 요약의 구역 값을 입력의 구역 순서로 찾는다.
  const count = input.zones.length;
  const inRange = (index: number) => Number.isInteger(index) && index >= 0 && index < count;
  if (digest.zoneHighShares.length !== count || !digest.opinion.zoneIndexes.every(inRange)) bad(place);
  return { input, digest };
}

function readZone(value: unknown, place: Place, shapeAt: ShapeAt): PlanZone {
  const zone = record(value, place);
  const { form, repaired } = readForm(zone["form"]);
  if (repaired) bad(place);
  return {
    id: readId(zone["id"], place),
    name: readName(zone["name"], place),
    geometry: shapeAt(zone["shape"], place),
    form,
  };
}

function readAlternative(value: unknown, place: Place, shapeAt: ShapeAt): Alternative {
  const source = record(value, place);
  const buffer = source["buffer"];
  const items = array(source["zones"], place);
  if (items.length === 0) bad(place);
  if (items.length > MAX_ALTERNATIVE_ZONES) over(place);
  const zones = items.map((item, index) => readZone(item, { ...place, zone: index + 1 }, shapeAt));
  uniqueIds(zones, place);
  return {
    id: readId(source["id"], place),
    name: readName(source["name"], place),
    buffer: typeof buffer === "string" && buffer.length <= MAX_FIELD_LENGTH ? buffer : bad(place),
    zones,
    result: readResult(source["result"], place, shapeAt),
  };
}

function readAlternatives(value: unknown, place: Place, shapeAt: ShapeAt): Alternative[] {
  const items = array(value, place);
  if (items.length > MAX_ALTERNATIVES) over(place);
  const alternatives = items.map((item, index) => readAlternative(item, { ...place, alternative: index + 1 }, shapeAt));
  uniqueIds(alternatives, place);
  return alternatives;
}

/** 대안이 있으면 기준안은 늘 그 가운데 하나다. */
function readBaseline(value: unknown, alternatives: readonly Alternative[], place: Place): string | null {
  if (value === null) return alternatives[0]?.id ?? null;
  return typeof value === "string" && alternatives.some((item) => item.id === value) ? value : bad(place);
}

function readVersion(value: unknown, place: Place, shapeAt: ShapeAt): PlanVersion {
  const version = record(value, place);
  const alternatives = readAlternatives(version["alternatives"], place, shapeAt);
  const fromFile = version["fromFile"];
  return {
    id: readId(version["id"], place),
    name: readName(version["name"], place),
    savedAt: checked(dateText, version["savedAt"], place),
    fromFile: typeof fromFile === "boolean" ? fromFile : bad(place),
    baselineId: readBaseline(version["baselineId"], alternatives, place),
    alternatives,
  };
}

function readPlan(document: Record<string, unknown>): Plan {
  const top: Place = { version: null, alternative: null, zone: null };
  const shapeAt = shapeReader(array(document["shapes"], top));
  const plan = record(document["plan"], top);
  const memo = plan["memo"];
  if (typeof memo !== "string") bad(top);
  if ([...memo].length > MAX_MEMO_LENGTH) over(top);
  const alternatives = readAlternatives(plan["alternatives"], top, shapeAt);
  const items = array(plan["versions"], top);
  if (items.length > MAX_VERSIONS) over(top);
  const versions = items.map((item, index) => readVersion(item, { ...top, version: index + 1 }, shapeAt));
  uniqueIds(versions, top);
  return {
    id: readId(plan["id"], top),
    name: readName(plan["name"], top),
    memo,
    baselineId: readBaseline(plan["baselineId"], alternatives, top),
    alternatives,
    versions,
    createdAt: checked(dateText, plan["createdAt"], top),
    updatedAt: checked(dateText, plan["updatedAt"], top),
  };
}

export function readDocument(raw: string): ReadDocument {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { ok: false, reason: "notJson" };
  }
  if (!isRecord(parsed) || parsed["format"] !== PLAN_FORMAT) return { ok: false, reason: "notPlan" };
  const version = parsed["version"];
  if (typeof version === "number" && Number.isInteger(version) && version > PLAN_FORMAT_VERSION) {
    return { ok: false, reason: "newer" };
  }
  try {
    if (version !== PLAN_FORMAT_VERSION) bad({ version: null, alternative: null, zone: null });
    return { ok: true, plan: readPlan(parsed) };
  } catch (error) {
    if (error instanceof Rejected) return { ok: false, reason: error.reason, place: error.place };
    throw error;
  }
}

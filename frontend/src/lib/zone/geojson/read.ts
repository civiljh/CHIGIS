/**
 * QGIS 같은 도구에서 만든 GeoJSON 파일에서 개발 구역의 후보를 읽는다. 파일은 이 브라우저에서만 읽는다.
 * 좌표계나 도형이 이상하면 짐작해서 고치지 않고 이유를 알린다. 구멍과 바깥 고리, 구멍끼리의 관계는
 * 서버가 판단하므로 여기서 거르지 않는다.
 * JSON 오류 문장에는 파일 내용(이름, 좌표)이 들어갈 수 있어 오류를 콘솔에 남기지 않는다.
 */
import type { Bounds, PolygonGeometry } from "@/lib/api";
import {
  emptyConditionForm,
  isDevelopmentType,
  parseConditions,
  type ConditionField,
  type ConditionForm,
} from "../conditions";
import { boundsOf, measurePolygon } from "../geometry";
import { NAME_LIMIT } from "../record";
import { MAX_VERTICES, MIN_AREA_M2, cleanRing, exceedsAreaLimit, isSelfIntersecting, type Position } from "../shape";
import { loadZones } from "../storage";
import { CONDITION_PROPERTIES, EXPORT_SOURCE } from "./properties";

export const MAX_FILE_BYTES = 5 * 1024 * 1024;
export const MAX_CANDIDATES = 200;

export type CandidateProblem =
  | "badPoints"
  | "notClosed"
  | "tooManyVertices"
  | "crossing"
  | "outside"
  | "tooSmall"
  | "tooLarge";

/** 면이 아니어서 건너뛴 것의 수 */
export interface SkippedCounts {
  points: number;
  lines: number;
  others: number;
}

export type FileProblem =
  | {
      kind:
        | "wrongType"
        | "tooBig"
        | "unreadable"
        | "empty"
        | "encoding"
        | "notReadable"
        | "notGeoJson"
        | "notLonLat"
        | "swapped";
    }
  /** name은 파일에 적힌 좌표계 이름. 읽을 수 없으면 null */
  | { kind: "crs"; name: string | null }
  | { kind: "noPolygon"; skipped: SkippedCounts };

interface CandidateBase {
  /** 파일에서 몇 번째 면인지(1부터). 면마다 다르다. */
  order: number;
  /** properties에서 찾은 이름. 없으면 null */
  name: string | null;
  /** 이 화면에서 내보낸 파일의 개발 조건. 그 파일이 아니거나 올바르지 않으면 null */
  form: ConditionForm | null;
  /** 개발 조건이 올바르지 않아 버렸음 */
  formDropped: boolean;
}

type Shape =
  | { problem: null; geometry: PolygonGeometry; areaM2: number }
  | { problem: CandidateProblem; geometry: null; areaM2: number | null };

export type Candidate = CandidateBase & Shape;

export type ReadOutcome =
  | { ok: true; candidates: readonly Candidate[]; total: number; skipped: SkippedCounts }
  | { ok: false; problem: FileProblem };

const failed = (problem: FileProblem): ReadOutcome => ({ ok: false, problem });

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isNumber = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);

const asArray = (value: unknown): readonly unknown[] => (Array.isArray(value) ? value : []);

const own = (record: Record<string, unknown>, key: string): unknown =>
  Object.hasOwn(record, key) ? record[key] : undefined;

// ── 좌표계 ────────────────────────────────────────────────

/** 경위도로 받는 좌표계 이름. EPSG:4326도 GeoJSON에서는 경도, 위도 순서로 적는다. */
const LON_LAT_CRS: readonly RegExp[] = [
  /^(?:urn:(?:x-)?ogc:def:crs:)?(?:OGC:(?:1\.3:|:)?)?CRS84$/i,
  /^(?:urn:(?:x-)?ogc:def:crs:)?EPSG:(?:[\d.]*:)?4326$/i,
  /^https?:\/\/www\.opengis\.net\/def\/crs\/(?:OGC\/1\.3\/CRS84|EPSG\/0\/4326)$/i,
];
const EPSG_CODE = /EPSG:(?:[\d.]*:)?(\d+)$/i;
const MAX_CRS_NAME = 80;

function shortCrsName(name: string): string {
  const code = EPSG_CODE.exec(name)?.[1];
  return code === undefined ? [...name].slice(0, MAX_CRS_NAME).join("") : `EPSG:${code}`;
}

/** 예전 형식의 `crs` 항목이 없거나 경위도면 null */
function foreignCrs(value: Record<string, unknown>): FileProblem | null {
  if (!Object.hasOwn(value, "crs")) return null;
  const crs = value["crs"];
  const properties = isRecord(crs) ? crs["properties"] : undefined;
  const name = isRecord(properties) ? properties["name"] : undefined;
  if (typeof name !== "string") return { kind: "crs", name: null };
  const trimmed = name.trim();
  if (LON_LAT_CRS.some((pattern) => pattern.test(trimmed))) return null;
  return { kind: "crs", name: shortCrsName(trimmed) };
}

/** 값만 보고 경위도가 아니거나 순서가 뒤바뀐 파일을 가려낸다. 바꿔 읽지 않고 거절한다. */
function foreignValues(polygons: readonly RawPolygon[]): "swapped" | "notLonLat" | null {
  let outOfRange = false;
  for (const { rings } of polygons) {
    for (const ring of asArray(rings)) {
      for (const position of asArray(ring)) {
        const [lon, lat] = asArray(position);
        if (!isNumber(lon) || !isNumber(lat)) continue;
        // 위도는 90을 넘을 수 없으므로 범위 확인보다 먼저 본다.
        if (lon >= 33 && lon <= 39 && lat >= 124 && lat <= 132) return "swapped";
        outOfRange ||= Math.abs(lon) > 180 || Math.abs(lat) > 90;
      }
    }
  }
  return outOfRange ? "notLonLat" : null;
}

// ── 파일의 구조 ────────────────────────────────────────────

interface RawPolygon {
  rings: unknown;
  properties: unknown;
  /** 여러 면(MultiPolygon)을 나눈 것이면 파일에 나온 순서(1부터). 면이 하나면 null */
  part: number | null;
}

interface Collected {
  polygons: RawPolygon[];
  skipped: SkippedCounts;
}

const GEOMETRY_TYPES: ReadonlySet<unknown> = new Set([
  "Point",
  "MultiPoint",
  "LineString",
  "MultiLineString",
  "Polygon",
  "MultiPolygon",
  "GeometryCollection",
]);

/** 읽을 면을 모으고 건너뛴 것을 센다. 여러 면(MultiPolygon)은 면마다 나눈다. */
function collectPolygons(root: unknown): Collected | FileProblem {
  if (!isRecord(root)) return { kind: "notGeoJson" };
  const polygons: RawPolygon[] = [];
  const skipped: SkippedCounts = { points: 0, lines: 0, others: 0 };

  function addGeometry(geometry: unknown, properties: unknown): FileProblem | null {
    if (!isRecord(geometry)) {
      skipped.others += 1;
      return null;
    }
    const foreign = foreignCrs(geometry);
    if (foreign) return foreign;
    switch (geometry["type"]) {
      case "Polygon":
        polygons.push({ rings: geometry["coordinates"], properties, part: null });
        break;
      case "MultiPolygon": {
        const parts = geometry["coordinates"];
        if (!Array.isArray(parts)) polygons.push({ rings: null, properties, part: null });
        else if (parts.length === 0) skipped.others += 1;
        else {
          parts.forEach((rings, index) => {
            polygons.push({ rings, properties, part: parts.length > 1 ? index + 1 : null });
          });
        }
        break;
      }
      case "Point":
      case "MultiPoint":
        skipped.points += 1;
        break;
      case "LineString":
      case "MultiLineString":
        skipped.lines += 1;
        break;
      default:
        skipped.others += 1;
    }
    return null;
  }

  function addFeature(feature: unknown): FileProblem | null {
    if (!isRecord(feature) || feature["type"] !== "Feature") {
      skipped.others += 1;
      return null;
    }
    return foreignCrs(feature) ?? addGeometry(feature["geometry"], feature["properties"]);
  }

  const foreign = foreignCrs(root);
  if (foreign) return foreign;
  let problem: FileProblem | null = null;
  if (root["type"] === "FeatureCollection") {
    const features = root["features"];
    if (!Array.isArray(features)) return { kind: "notGeoJson" };
    for (const feature of features) {
      problem = addFeature(feature);
      if (problem) break;
    }
  } else if (root["type"] === "Feature") {
    problem = addFeature(root);
  } else if (GEOMETRY_TYPES.has(root["type"])) {
    problem = addGeometry(root, null);
  } else {
    return { kind: "notGeoJson" };
  }
  return problem ?? { polygons, skipped };
}

// ── 면 하나 ────────────────────────────────────────────────

/** 고리와 위치의 모양을 확인하고 높이 값을 버린다. 숫자가 아닌 것이 있으면 null */
function readRings(value: unknown): Position[][] | null {
  if (!Array.isArray(value) || value.length === 0) return null;
  const rings: Position[][] = [];
  for (const item of value) {
    if (!Array.isArray(item)) return null;
    const ring: Position[] = [];
    for (const position of item) {
      const [lon, lat] = asArray(position);
      if (!isNumber(lon) || !isNumber(lat)) return null;
      ring.push([lon, lat]);
    }
    rings.push(ring);
  }
  return rings;
}

const isClosed = (ring: readonly Position[]): boolean => {
  const first = ring[0];
  const last = ring.at(-1);
  return first !== undefined && last !== undefined && first[0] === last[0] && first[1] === last[1];
};

const overlaps = ([west, south, east, north]: Bounds, [w, s, e, n]: Bounds): boolean =>
  west <= e && w <= east && south <= n && s <= north;

const broken = (problem: CandidateProblem, areaM2: number | null = null): Shape => ({
  problem,
  geometry: null,
  areaM2: areaM2 !== null && areaM2 > 0 ? areaM2 : null,
});

/** 좌표를 정리하고(높이 버림, 8자리, 잇따른 같은 점 제거) 쓸 수 있는 면인지 본다. */
function readShape(value: unknown, studyBounds: Bounds): Shape {
  const rings = readRings(value);
  if (rings === null || rings.some((ring) => ring.length === 0)) return broken("badPoints");
  // cleanRing은 열린 고리도 닫으므로 먼저 확인한다.
  if (!rings.every(isClosed)) return broken("notClosed");
  const cleaned = rings.map(cleanRing);
  if (cleaned.some((ring) => ring.length < 4)) return broken("badPoints");

  const geometry: PolygonGeometry = { type: "Polygon", coordinates: cleaned };
  // 선이 만나는지 재는 일은 꼭짓점 수의 제곱이라, 수를 먼저 막는다.
  if (cleaned.reduce((sum, ring) => sum + ring.length - 1, 0) > MAX_VERTICES) {
    return broken("tooManyVertices", measurePolygon(geometry).areaM2);
  }
  const { areaM2 } = measurePolygon(geometry);
  if (!overlaps(boundsOf(geometry), studyBounds)) return broken("outside", areaM2);
  // 선이 만나는 면의 면적은 뜻이 없어 보이지 않는다.
  if (cleaned.some(isSelfIntersecting)) return broken("crossing");
  if (areaM2 < MIN_AREA_M2) return broken("tooSmall", areaM2);
  if (exceedsAreaLimit(areaM2)) return broken("tooLarge", areaM2);
  return { problem: null, geometry, areaM2 };
}

// ── 이름과 개발 조건 ────────────────────────────────────────

const NAME_KEYS = ["name", "NAME", "이름", "명칭", "title"] as const;

/** 나눈 면은 목록과 지도에서 구별되게 번호를 붙이고, 번호까지 이름의 길이를 넘지 않게 앞을 줄인다. */
function readName(properties: unknown, part: number | null): string | null {
  if (!isRecord(properties)) return null;
  const suffix = part === null ? "" : ` (${part})`;
  for (const key of NAME_KEYS) {
    const value = own(properties, key);
    if (typeof value !== "string") continue;
    const name = [...value.trim()].slice(0, NAME_LIMIT - suffix.length).join("").trim();
    if (name !== "") return name + suffix;
  }
  return null;
}

/** 저장한 구역을 다시 읽을 때의 확인을 그대로 거친다. 도형은 읽기 확인에만 쓰는 값이다. */
function survivesStorage(form: ConditionForm): boolean {
  const geometry: PolygonGeometry = { type: "Polygon", coordinates: [[[0, 0], [0, 1], [1, 1], [0, 0]]] };
  const zones = [{ id: "import-check", name: "구역", geometry, form }];
  const stored = loadZones({ getItem: () => JSON.stringify({ version: 1, zones }), setItem: () => undefined });
  return stored.zones.length === 1 && !stored.lost;
}

/**
 * 이 화면에서 내보낸 파일의 개발 조건. 하나라도 틀리면 조건은 모두 버린다.
 * 값이 비어 있으면(null) 새 구역의 값 그대로 둔다. 분석 결과 항목은 읽지 않는다.
 */
function readConditions(properties: unknown): Pick<CandidateBase, "form" | "formDropped"> {
  if (!isRecord(properties) || own(properties, "source") !== EXPORT_SOURCE) return { form: null, formDropped: false };
  const dropped = { form: null, formDropped: true };
  const form = emptyConditionForm();
  for (const field of Object.keys(CONDITION_PROPERTIES) as ConditionField[]) {
    const value = own(properties, CONDITION_PROPERTIES[field]) ?? null;
    if (value === null) continue;
    if (field === "developmentType") {
      if (value === "") continue;
      if (!isDevelopmentType(value)) return dropped;
      form.developmentType = value;
    } else if (isNumber(value)) {
      form[field] = String(value);
    } else {
      return dropped;
    }
  }
  // 분석할 때와 같은 범위 확인. 개발 유형을 고르지 않은 것은 틀린 것이 아니다.
  const parsed = parseConditions(form);
  const invalid = !parsed.ok && Object.keys(parsed.errors).some((field) => field !== "developmentType");
  return invalid || !survivesStorage(form) ? dropped : { form, formDropped: false };
}

// ── 파일 읽기 ──────────────────────────────────────────────

export function readGeoJson(text: string, studyBounds: Bounds): ReadOutcome {
  if (text.trim() === "") return failed({ kind: "empty" });
  let root: unknown;
  try {
    root = JSON.parse(text);
  } catch {
    return failed({ kind: "notReadable" });
  }
  const collected = collectPolygons(root);
  if ("kind" in collected) return failed(collected);
  const { polygons, skipped } = collected;
  if (polygons.length === 0) return failed({ kind: "noPolygon", skipped });
  const foreign = foreignValues(polygons);
  if (foreign) return failed({ kind: foreign });
  const candidates = polygons.slice(0, MAX_CANDIDATES).map(
    ({ rings, properties, part }, index): Candidate => ({
      order: index + 1,
      name: readName(properties, part),
      ...readConditions(properties),
      ...readShape(rings, studyBounds),
    }),
  );
  return { ok: true, candidates, total: polygons.length, skipped };
}

const GEOJSON_FILE = /\.(?:geo)?json$/i;

/** 확장자와 크기를 먼저 보고, 맞지 않으면 내용을 읽지 않는다. */
export async function readZoneFile(file: File, studyBounds: Bounds): Promise<ReadOutcome> {
  if (!GEOJSON_FILE.test(file.name)) return failed({ kind: "wrongType" });
  if (file.size > MAX_FILE_BYTES) return failed({ kind: "tooBig" });
  let buffer: ArrayBuffer;
  try {
    buffer = await file.arrayBuffer();
  } catch {
    return failed({ kind: "unreadable" });
  }
  let text: string;
  try {
    // 글자가 깨진 채로 이름을 읽지 않는다. 앞의 BOM은 지운다.
    text = new TextDecoder("utf-8", { fatal: true }).decode(buffer);
  } catch {
    return failed({ kind: "encoding" });
  }
  return readGeoJson(text, studyBounds);
}

/**
 * 구역 분석 자료를 새 탭의 보고서 화면으로 넘기는 저장소.
 * 주소에는 무작위 이름만 남고, 좌표와 구역 이름이 든 자료는 이 브라우저의 저장소에만 둔다(ADR-0007).
 */
import type { DevelopmentType, PolygonGeometry } from "@/lib/api";
// 응답 확인 함수는 `@/lib/api`가 내보내지 않아 모듈에서 바로 가져온다.
import { checkZoneAnalysis } from "@/lib/api/check-zone";
import { dateText, fail, list, nullable, num, object, oneOf, sized, text, type Check } from "@/lib/api/validate";
import type { Language } from "@/lib/i18n/language";
import { isDevelopmentType } from "@/lib/zone/conditions";
import type { ZoneReportInput } from "@/lib/zone/report-input";

export const REPORT_KEY_PREFIX = "chigis.report.v1.";
export const MAX_REPORTS = 5;
const VERSION = 1;
const ID_LENGTH = 8;
/** 32개라서 바이트의 아래 5비트를 쓰면 고르게 뽑힌다. */
const ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567";
const ID_PATTERN = new RegExp(`^[${ID_ALPHABET}]{${ID_LENGTH}}$`);

export type ReportStorage = Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length">;

export type StoredReport =
  /** `language`는 분석을 받은 언어다. 없으면(예전에 저장한 것) 한국어다. */
  | { status: "ready"; input: ZoneReportInput; createdAt: string; language?: Language | undefined }
  | { status: "missing" }
  | { status: "broken" };

export function createReportId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(ID_LENGTH));
  return Array.from(bytes, (byte) => ID_ALPHABET[byte & 31]).join("");
}

export function reportHref(id: string): string {
  return `/report/#${id}`;
}

export function reportIdFromHash(hash: string): string | null {
  const id = hash.startsWith("#") ? hash.slice(1) : "";
  return ID_PATTERN.test(id) ? id : null;
}

const storageKey = (id: string) => `${REPORT_KEY_PREFIX}${id}`;

/** 저장하지 못하면 `false`. `createdAt`은 문서를 만든 시각, `language`는 분석의 서버 문장을 받은 언어다. */
export function saveReport(
  storage: ReportStorage | null,
  id: string,
  input: ZoneReportInput,
  createdAt: string,
  language?: Language,
): boolean {
  if (storage === null) return false;
  const key = storageKey(id);
  try {
    storage.setItem(key, JSON.stringify({ version: VERSION, createdAt, language, input }));
  } catch {
    return false;
  }
  pruneReports(storage, key);
  return true;
}

function createdTime(raw: string | null): number {
  try {
    const { createdAt } = JSON.parse(raw ?? "") as { createdAt?: unknown };
    const time = typeof createdAt === "string" ? Date.parse(createdAt) : Number.NaN;
    return Number.isNaN(time) ? 0 : time;
  } catch {
    return 0;
  }
}

/** 방금 저장한 것과 그 밖의 최신 것만 남긴다. 지우지 못해도 저장은 성공한 것이다. */
function pruneReports(storage: ReportStorage, keep: string): void {
  try {
    // 지우면 순서 번호가 바뀌므로 먼저 모두 모은다.
    const others: { key: string; time: number }[] = [];
    for (let index = 0; index < storage.length; index += 1) {
      const key = storage.key(index);
      if (key === null || key === keep || !key.startsWith(REPORT_KEY_PREFIX)) continue;
      others.push({ key, time: createdTime(storage.getItem(key)) });
    }
    others.sort((a, b) => b.time - a.time);
    for (const { key } of others.slice(MAX_REPORTS - 1)) storage.removeItem(key);
  } catch {
    // 저장소가 막히면 예전 항목이 남을 뿐이다.
  }
}

const optional =
  <T>(check: Check<T>): Check<T | undefined> =>
  (value, path) =>
    value === undefined ? undefined : check(value, path);

const position = sized(2, num) as Check<readonly [number, number]>;

const ring: Check<readonly (readonly [number, number])[]> = (value, path) => {
  const points = list(position)(value, path);
  return points.length >= 4 ? points : fail(path);
};

const polygon: Check<PolygonGeometry> = object({ type: oneOf("Polygon"), coordinates: list(ring) }) as Check<PolygonGeometry>;

const developmentType: Check<DevelopmentType> = (value, path) => (isDevelopmentType(value) ? value : fail(path));

const zoneRequest = object({
  name: text,
  geometry: polygon,
  buffer_m: optional(num),
  conditions: object({
    development_type: developmentType,
    building_area_m2: optional(nullable(num)),
    infrastructure_area_m2: optional(nullable(num)),
    floors_above: optional(nullable(num)),
    floors_below: optional(nullable(num)),
    excavation_depth_m: optional(nullable(num)),
  }),
});

const version: Check<typeof VERSION> = (value, path) => (value === VERSION ? VERSION : fail(path));

const storedReport = object({
  version,
  createdAt: dateText,
  language: optional(oneOf("en", "ko")),
  input: object({
    zone: object({ name: text, geometry: polygon }),
    request: zoneRequest,
    analysis: checkZoneAnalysis,
  }),
});

export function readReport(storage: ReportStorage | null, id: string | null): StoredReport {
  if (storage === null || id === null) return { status: "missing" };
  let raw: string | null;
  try {
    raw = storage.getItem(storageKey(id));
  } catch {
    return { status: "missing" };
  }
  if (raw === null) return { status: "missing" };
  try {
    const { input, createdAt, language } = storedReport(JSON.parse(raw), "");
    return { status: "ready", input, createdAt, language };
  } catch {
    return { status: "broken" };
  }
}

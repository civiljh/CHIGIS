/**
 * 관계 그래프 `GET /api/v1/graph` (docs/API.md 10장, ADR-0010).
 * 선은 "설명문이나 유산 이름에 그 이름이 나온다"와 "지정·보호구역이 겹치거나 가깝다"는 뜻일 뿐이다.
 * 여기서는 항목의 형식만 확인한다. 서로 가리키는 것이 맞는지는 `@/lib/graph/model`이 확인한다.
 */
import { request, type RequestOptions } from "./client";
import type { HeritageTypeKey } from "./types";
import { dateText, fail, flag, list, nullable, num, object, oneOf, optional, text, type Check } from "./validate";

export type EntityKind = "person" | "temple" | "text";
export type MentionVia = "name" | "text";
export type RelationKind = "overlap" | "inside" | "same" | "near";

export interface GraphInputs {
  context_sha256: string;
  attributes_sha256: string;
  descriptions_sha256: string;
  dictionary_sha256: string;
  dictionary_version: number;
}

export interface GraphSpatial {
  near_distance_m: number;
  method: "postgis" | "shapely";
  /** PostGIS로 계산했을 때만 */
  postgis_version: string | null;
  /** PostGIS와 Shapely의 결과를 비교해 같았다 */
  verified: boolean;
}

export interface GraphHeritage {
  code: string;
  name: string;
  /** 영어로 받은 응답에만 있는 원래 한국어 이름 */
  name_ko?: string;
  designation: string;
  type: HeritageTypeKey | null;
  era: string | null;
  lon: number;
  lat: number;
  relocated: boolean;
}

export interface GraphEntity {
  id: string;
  kind: EntityKind;
  name: string;
  /** 영어로 받은 응답에만 있는 원래 한국어 이름 */
  name_ko?: string;
  /** 인물 */
  role: string | null;
  dynasty: string | null;
  reign_start: number | null;
  /** 절 */
  in_gyeongju: boolean | null;
  place: string | null;
  /** 문헌 */
  category: string | null;
}

export interface GraphOccurrence {
  /** `sentences[유산]`의 문장 번호 */
  sentence: number;
  /** 그 문장 안의 글자 위치(유니코드 코드 포인트, 끝은 제외) */
  start: number;
  end: number;
  regnal_year: number | null;
  year: number | null;
  /** 연표로 계산한 해와 서기가 맞는지. 서기가 없으면 null */
  ok: boolean | null;
}

export interface GraphMention {
  heritage: string;
  entity: string;
  via: readonly MentionVia[];
  /** 설명문의 근거. 유산 이름에만 나오면 빈 목록 */
  occurrences: readonly GraphOccurrence[];
}

export interface GraphRelation {
  a: string;
  b: string;
  /** `inside`는 `a`가 `b` 안이라는 뜻이고 나머지는 방향이 없다. */
  kind: RelationKind;
  /** `overlap`은 겹친 넓이(㎡), `near`는 거리(m), 나머지는 null */
  value: number | null;
}

export interface GraphSummary {
  heritage_count: number;
  entity_count: number;
  mention_count: number;
  relation_count: number;
  ambiguous_names: readonly { name: string; name_ko?: string; count: number }[];
  regnal_checked: number;
  regnal_mismatched: number;
  heritage_without_mention: number;
  heritage_without_relation: number;
}

export interface GraphResult {
  schema_version: 1;
  created_at: string;
  analysis_id: string;
  inputs: GraphInputs;
  spatial: GraphSpatial;
  heritage: readonly GraphHeritage[];
  entities: readonly GraphEntity[];
  /** 유산 코드 → 근거 문장 */
  sentences: Readonly<Record<string, readonly string[]>>;
  mentions: readonly GraphMention[];
  relations: readonly GraphRelation[];
  summary: GraphSummary;
  notes: readonly string[];
}

export interface GraphResponse {
  available: boolean;
  result: GraphResult | null;
}

const whole: Check<number> = (value, path) =>
  typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : fail(path);

const integer: Check<number> = (value, path) =>
  typeof value === "number" && Number.isInteger(value) ? value : fail(path);

const version: Check<1> = (value, path) => (value === 1 ? 1 : fail(path));

const inputs = object({
  context_sha256: text,
  attributes_sha256: text,
  descriptions_sha256: text,
  dictionary_sha256: text,
  dictionary_version: whole,
});

const spatial = object({
  near_distance_m: num,
  method: oneOf("postgis", "shapely"),
  postgis_version: nullable(text),
  verified: flag,
});

const heritage = object({
  code: text,
  name: text,
  name_ko: optional(text),
  designation: text,
  type: nullable(oneOf("tomb", "buddhist", "fortress", "living")),
  era: nullable(text),
  lon: num,
  lat: num,
  relocated: flag,
});

const entity = object({
  id: text,
  kind: oneOf("person", "temple", "text"),
  name: text,
  name_ko: optional(text),
  role: nullable(text),
  dynasty: nullable(text),
  reign_start: nullable(integer),
  in_gyeongju: nullable(flag),
  place: nullable(text),
  category: nullable(text),
});

const occurrence = object({
  sentence: whole,
  start: whole,
  end: whole,
  regnal_year: nullable(integer),
  year: nullable(integer),
  ok: nullable(flag),
});

const viaList: Check<readonly MentionVia[]> = (value, path) => {
  const found = list(oneOf("name", "text"))(value, path);
  return found.length > 0 ? found : fail(path);
};

const mention = object({ heritage: text, entity: text, via: viaList, occurrences: list(occurrence) });

const relationShape = object({ a: text, b: text, kind: oneOf("overlap", "inside", "same", "near"), value: nullable(num) });

/** 잰 값은 겹침과 가까움에만 있다. */
const relation: Check<GraphRelation> = (value, path) => {
  const item = relationShape(value, path);
  const measured = item.kind === "overlap" || item.kind === "near";
  return (item.value !== null) === measured ? item : fail(`${path}.value`);
};

const summary = object({
  heritage_count: whole,
  entity_count: whole,
  mention_count: whole,
  relation_count: whole,
  ambiguous_names: list(object({ name: text, name_ko: optional(text), count: whole })),
  regnal_checked: whole,
  regnal_mismatched: whole,
  heritage_without_mention: whole,
  heritage_without_relation: whole,
});

const sentenceList = list(text);

/** 키가 유산 코드인 객체. `object`는 정해진 항목만 확인하므로 따로 만든다. */
const sentences: Check<Readonly<Record<string, readonly string[]>>> = (value, path) => {
  if (typeof value !== "object" || value === null || Array.isArray(value)) fail(path);
  const record = value as Record<string, unknown>;
  // 키(유산 코드)는 형식 오류의 위치에 담지 않는다.
  for (const item of Object.values(record)) sentenceList(item, `${path}[]`);
  return record as Record<string, readonly string[]>;
};

const graphResult: Check<GraphResult> = object({
  schema_version: version,
  created_at: dateText,
  analysis_id: text,
  inputs,
  spatial,
  heritage: list(heritage),
  entities: list(entity),
  sentences,
  mentions: list(mention),
  relations: list(relation),
  summary,
  notes: list(text),
});

const response = object({ available: flag, result: nullable(graphResult) });

const checkGraph: Check<GraphResponse> = (value, path) => {
  const { available, result } = response(value, path);
  // `available`과 `result`는 함께 있거나 함께 없다.
  if (available !== (result !== null)) fail(path ? `${path}.result` : "result");
  return value as GraphResponse;
};

const NONE: GraphResponse = { available: false, result: null };

export function getGraph(options?: RequestOptions): Promise<GraphResponse> {
  return request({ url: "/api/v1/graph", check: checkGraph, timeoutMs: 20_000, whenMissing: NONE }, options);
}

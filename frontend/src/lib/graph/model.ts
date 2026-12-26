/**
 * 관계 그래프의 응답을 찾아보기 좋은 모양으로 바꾼다. 화면은 이것만 쓴다.
 * 없는 유산·이름·문장 번호를 가리키거나 글자 위치가 문장 밖이면 조용히 빼지 않고 형식 오류로 끝낸다.
 */
import { ApiError, type RequestOptions } from "@/lib/api";
import {
  getGraph,
  type EntityKind,
  type GraphEntity,
  type GraphHeritage,
  type GraphMention,
  type GraphRelation,
  type GraphResult,
} from "@/lib/api/graph";
import { apiMessages } from "@/lib/api/messages";

export type NodeKind = "heritage" | EntityKind;

/** 그림과 목록에 놓는 항목. `id`는 유산 코드 또는 이름 ID다. */
export interface NodeRef {
  id: string;
  kind: NodeKind;
  name: string;
  /** 서버가 이름을 영어로 옮겼을 때 함께 주는 원래 한국어 이름 */
  nameKo?: string | undefined;
}

export interface GraphIndex {
  result: GraphResult;
  heritage: ReadonlyMap<string, GraphHeritage>;
  entities: ReadonlyMap<string, GraphEntity>;
  mentionsOfHeritage: ReadonlyMap<string, readonly GraphMention[]>;
  mentionsOfEntity: ReadonlyMap<string, readonly GraphMention[]>;
  /** 유산에 닿은 모든 도형 관계(`a`와 `b` 어느 쪽이든) */
  relationsOfHeritage: ReadonlyMap<string, readonly GraphRelation[]>;
  sentencesOf: (code: string) => readonly string[];
}

/** 문서의 항목은 맞지만 서로 가리키는 것이 어긋난 곳. 위치만 남긴다. */
function broken(path: string): never {
  console.error(`서버 응답 형식 오류: ${path}`);
  throw new ApiError("format", apiMessages.format, { status: 200, path });
}

function byKey<T>(items: readonly T[], keyOf: (item: T) => string, path: string): Map<string, T> {
  const map = new Map<string, T>();
  items.forEach((item, index) => {
    if (map.has(keyOf(item))) broken(`${path}[${index}]`);
    map.set(keyOf(item), item);
  });
  return map;
}

function grouped<T>(map: Map<string, T[]>, key: string, item: T): void {
  const found = map.get(key);
  if (found) found.push(item);
  else map.set(key, [item]);
}

export function indexGraph(result: GraphResult): GraphIndex {
  const heritage = byKey(result.heritage, (item) => item.code, "heritage");
  const entities = byKey(result.entities, (item) => item.id, "entities");
  for (const code of Object.keys(result.sentences)) {
    if (!heritage.has(code)) broken("sentences");
  }
  const sentencesOf = (code: string): readonly string[] => result.sentences[code] ?? [];

  const mentionsOfHeritage = new Map<string, GraphMention[]>();
  const mentionsOfEntity = new Map<string, GraphMention[]>();
  const pairs = new Set<string>();
  /** 글자 위치는 코드 포인트 단위라 길이도 그렇게 센다. */
  const lengths = new Map<string, number[]>();
  const lengthsOf = (code: string): number[] => {
    let found = lengths.get(code);
    if (!found) {
      found = sentencesOf(code).map((sentence) => Array.from(sentence).length);
      lengths.set(code, found);
    }
    return found;
  };
  result.mentions.forEach((mention, index) => {
    const path = `mentions[${index}]`;
    if (!heritage.has(mention.heritage)) broken(`${path}.heritage`);
    if (!entities.has(mention.entity)) broken(`${path}.entity`);
    const pair = `${mention.heritage}\n${mention.entity}`;
    if (pairs.has(pair)) broken(path);
    pairs.add(pair);
    mention.occurrences.forEach((found, at) => {
      const length = lengthsOf(mention.heritage)[found.sentence];
      if (length === undefined) broken(`${path}.occurrences[${at}].sentence`);
      if (found.start >= found.end || found.end > length) broken(`${path}.occurrences[${at}].end`);
    });
    grouped(mentionsOfHeritage, mention.heritage, mention);
    grouped(mentionsOfEntity, mention.entity, mention);
  });

  const relationsOfHeritage = new Map<string, GraphRelation[]>();
  result.relations.forEach((relation, index) => {
    if (!heritage.has(relation.a)) broken(`relations[${index}].a`);
    if (!heritage.has(relation.b) || relation.a === relation.b) broken(`relations[${index}].b`);
    grouped(relationsOfHeritage, relation.a, relation);
    grouped(relationsOfHeritage, relation.b, relation);
  });

  return { result, heritage, entities, mentionsOfHeritage, mentionsOfEntity, relationsOfHeritage, sentencesOf };
}

/** `name_ko`는 형식 확인을 거친 항목에 그대로 남아 있다. 옮기지 않은 이름에는 없다. */
function refOf(id: string, kind: NodeKind, item: { name: string }): NodeRef {
  const nameKo = "name_ko" in item && typeof item.name_ko === "string" ? item.name_ko : undefined;
  return nameKo === undefined ? { id, kind, name: item.name } : { id, kind, name: item.name, nameKo };
}

/** 유산 코드나 이름 ID의 항목. 이 자료에 없으면 null */
export function nodeOf(index: GraphIndex, id: string): NodeRef | null {
  const site = index.heritage.get(id);
  if (site) return refOf(id, "heritage", site);
  const entity = index.entities.get(id);
  return entity ? refOf(id, entity.kind, entity) : null;
}

/** 찾아보는 모든 항목: 유산과 이름 */
export function allNodes(index: GraphIndex): NodeRef[] {
  return [
    ...index.result.heritage.map((site) => refOf(site.code, "heritage", site)),
    ...index.result.entities.map((entity) => refOf(entity.id, entity.kind, entity)),
  ];
}

export type GraphData = { available: false; index: null } | { available: true; index: GraphIndex };

/** `useRequest`에 넘기는 함수. 받지 못하거나 가리키는 것이 어긋나면 `ApiError`로 끝난다. */
export async function loadGraph(options: RequestOptions): Promise<GraphData> {
  const { result } = await getGraph(options);
  return result === null ? { available: false, index: null } : { available: true, index: indexGraph(result) };
}

/**
 * 고른 항목의 이웃과 그 순서. 그림과 목록이 같은 순서를 쓴다.
 * 순서는 나온 수와 도형의 거리·넓이로만 정하며, 중요하다는 뜻이 아니다.
 */
import type { GraphRelation } from "@/lib/api/graph";
import type { GraphIndex } from "./model";

/** 유산 둘의 도형 관계를 기준 유산에서 본 모양. 한 쌍에 관계가 둘이면 함께 담는다. */
export interface SpatialLink {
  same: boolean;
  /** 겹친 넓이(㎡). `overlap`이 없으면 null */
  overlapArea: number | null;
  /** 이웃이 기준 유산의 지정구역 안에 있다 */
  within: boolean;
  /** 이웃의 지정구역 안에 기준 유산이 있다 */
  contains: boolean;
  /** 떨어진 거리(m). `near`가 아니면 null */
  distance: number | null;
}

export interface SpatialNeighbor {
  code: string;
  link: SpatialLink;
}

/** 이름 하나가 유산에 나온 모양. `count`는 설명문에 나온 횟수다. */
export interface Appearance {
  id: string;
  count: number;
}

export interface Companion {
  id: string;
  /** 고른 이름과 같은 문장에 나온 문장 수 */
  sentences: number;
}

export interface FaintLink {
  name: string;
  heritage: string;
}

const byCode = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

function linkOf(relations: readonly GraphRelation[], from: string): SpatialLink {
  const link: SpatialLink = { same: false, overlapArea: null, within: false, contains: false, distance: null };
  for (const relation of relations) {
    if (relation.kind === "same") link.same = true;
    else if (relation.kind === "overlap") link.overlapArea = relation.value;
    else if (relation.kind === "near") link.distance = relation.value;
    else if (relation.a === from) link.contains = true;
    else link.within = true;
  }
  return link;
}

/** 도형 관계가 있는 유산을 이웃마다 묶은 것 */
function relationsByNeighbor(index: GraphIndex, code: string): Map<string, GraphRelation[]> {
  const found = new Map<string, GraphRelation[]>();
  for (const relation of index.relationsOfHeritage.get(code) ?? []) {
    const other = relation.a === code ? relation.b : relation.a;
    const list = found.get(other);
    if (list) list.push(relation);
    else found.set(other, [relation]);
  }
  return found;
}

/** `from`에서 본 `to`와의 관계. 도형 관계가 없으면 null */
export function linkBetween(index: GraphIndex, from: string, to: string): SpatialLink | null {
  const relations = relationsByNeighbor(index, from).get(to);
  return relations ? linkOf(relations, from) : null;
}

const rank = (link: SpatialLink): number => {
  if (link.same) return 0;
  return link.overlapArea !== null || link.within || link.contains ? 1 : 2;
};

function compareNeighbors(a: SpatialNeighbor, b: SpatialNeighbor): number {
  const order = rank(a.link) - rank(b.link);
  if (order !== 0) return order;
  if (rank(a.link) === 1) {
    const area = (b.link.overlapArea ?? 0) - (a.link.overlapArea ?? 0);
    if (area !== 0) return area;
  } else if (rank(a.link) === 2) {
    const distance = (a.link.distance ?? 0) - (b.link.distance ?? 0);
    if (distance !== 0) return distance;
  }
  return byCode(a.code, b.code);
}

/** 겹치거나 가까운 유산. `same` → 겹침·안(넓은 순) → 500m 안(가까운 순) → 코드 순 */
export function spatialNeighbors(index: GraphIndex, code: string): SpatialNeighbor[] {
  return [...relationsByNeighbor(index, code)]
    .map(([other, relations]) => ({ code: other, link: linkOf(relations, code) }))
    .sort(compareNeighbors);
}

const byCountThenId = (a: Appearance, b: Appearance): number => b.count - a.count || byCode(a.id, b.id);

/** 그 유산에 나오는 이름. 설명문에 나온 횟수가 많은 순 → ID 순 */
export function namesOfHeritage(index: GraphIndex, code: string): Appearance[] {
  return (index.mentionsOfHeritage.get(code) ?? [])
    .map((mention) => ({ id: mention.entity, count: mention.occurrences.length }))
    .sort(byCountThenId);
}

/** 그 이름이 나오는 유산. 설명문에 나온 횟수가 많은 순 → 코드 순 */
export function heritageOfEntity(index: GraphIndex, entity: string): Appearance[] {
  return (index.mentionsOfEntity.get(entity) ?? [])
    .map((mention) => ({ id: mention.heritage, count: mention.occurrences.length }))
    .sort(byCountThenId);
}

/** 같은 문장에 함께 나온 이름. 함께 나온 문장 수가 많은 순 → ID 순 */
export function companionsOfEntity(index: GraphIndex, entity: string): Companion[] {
  const shared = new Map<string, Set<string>>();
  for (const own of index.mentionsOfEntity.get(entity) ?? []) {
    const sentences = new Set(own.occurrences.map((found) => found.sentence));
    for (const other of index.mentionsOfHeritage.get(own.heritage) ?? []) {
      if (other.entity === entity) continue;
      for (const found of other.occurrences) {
        if (!sentences.has(found.sentence)) continue;
        // 같은 문장에 두 번 나와도 한 번만 세려고 (유산, 문장)으로 모은다.
        const where = `${own.heritage}\n${found.sentence}`;
        const seen = shared.get(other.entity);
        if (seen) seen.add(where);
        else shared.set(other.entity, new Set([where]));
      }
    }
  }
  return [...shared]
    .map(([id, sentences]) => ({ id, sentences: sentences.size }))
    .sort((a, b) => b.sentences - a.sentences || byCode(a.id, b.id));
}

/** 왼쪽 이름이 오른쪽 유산의 설명문이나 이름에도 나오면 잇는 옅은 선 */
export function faintLinks(index: GraphIndex, names: readonly string[], codes: readonly string[]): FaintLink[] {
  const links: FaintLink[] = [];
  for (const code of codes) {
    const present = new Set((index.mentionsOfHeritage.get(code) ?? []).map((mention) => mention.entity));
    for (const name of names) {
      if (present.has(name)) links.push({ name, heritage: code });
    }
  }
  return links;
}

/** 유산 두 곳 이상에 나오는 이름. 유산 수가 많은 순 → 이름순 → ID 순 */
export function widespreadNames(index: GraphIndex, limit: number): { id: string; heritage: number }[] {
  return [...index.mentionsOfEntity]
    .filter(([, mentions]) => mentions.length > 1)
    .map(([id, mentions]) => ({ id, name: index.entities.get(id)?.name ?? id, heritage: mentions.length }))
    .sort((a, b) => b.heritage - a.heritage || a.name.localeCompare(b.name, "ko") || byCode(a.id, b.id))
    .slice(0, limit)
    .map(({ id, heritage }) => ({ id, heritage }));
}

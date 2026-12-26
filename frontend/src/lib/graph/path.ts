/**
 * 두 항목을 잇는 가장 적은 단계의 길. 글의 관계와 공간 관계를 모두 쓴다.
 * 역사적 순서나 인과가 아니다.
 */
import type { GraphMention, GraphOccurrence } from "@/lib/api/graph";
import type { GraphIndex } from "./model";
import { linkBetween, type SpatialLink } from "./neighbors";

export type PathStep =
  | {
      kind: "mention";
      from: string;
      to: string;
      heritage: string;
      entity: string;
      /** 처음 나온 곳. 유산 이름에만 나오면 null */
      occurrence: GraphOccurrence | null;
    }
  | { kind: "spatial"; from: string; to: string; link: SpatialLink };

/** 점마다 이어진 점. 한 쌍에 관계가 둘이어도 점 하나로 센다. */
function neighbourSets(index: GraphIndex): Map<string, Set<string>> {
  const sets = new Map<string, Set<string>>();
  const join = (a: string, b: string): void => {
    for (const [from, to] of [
      [a, b],
      [b, a],
    ] as const) {
      const found = sets.get(from);
      if (found) found.add(to);
      else sets.set(from, new Set([to]));
    }
  };
  for (const mention of index.result.mentions) join(mention.heritage, mention.entity);
  for (const relation of index.result.relations) join(relation.a, relation.b);
  return sets;
}

/**
 * 어떤 점으로 들어가는 비용은 `1 + 0.01 × ln(그 점에 이어진 점의 수)`다. 곧 단계 수가 먼저이고, 단계가
 * 같으면 이어진 점 수의 곱이 작은 길이며, 그것도 같으면 ID를 차례로 견주어 앞서는 길이다.
 * 곱을 정수로 견주어 더하는 순서에 따른 반올림 차이가 생기지 않게 한다.
 */
interface Reach {
  steps: number;
  load: bigint;
  ids: readonly string[];
}

function comesBefore(a: Reach, b: Reach): boolean {
  if (a.steps !== b.steps) return a.steps < b.steps;
  if (a.load !== b.load) return a.load < b.load;
  for (const [at, id] of a.ids.entries()) {
    const other = b.ids[at]!;
    if (id !== other) return id < other;
  }
  return false;
}

/** 없는 항목이거나 이어지는 길이 없으면 null. 같은 항목이면 그 점 하나 */
export function findPath(index: GraphIndex, from: string, to: string): string[] | null {
  const known = (id: string): boolean => index.heritage.has(id) || index.entities.has(id);
  if (!known(from) || !known(to)) return null;
  if (from === to) return [from];
  const neighbours = neighbourSets(index);
  const open = new Map<string, Reach>([[from, { steps: 0, load: 1n, ids: [from] }]]);
  const done = new Set<string>();
  for (;;) {
    let id: string | null = null;
    let reach: Reach | null = null;
    for (const [candidate, found] of open) {
      if (reach === null || comesBefore(found, reach)) [id, reach] = [candidate, found];
    }
    if (id === null || reach === null) return null;
    if (id === to) return [...reach.ids];
    open.delete(id);
    done.add(id);
    for (const next of neighbours.get(id) ?? []) {
      if (done.has(next)) continue;
      const through: Reach = {
        steps: reach.steps + 1,
        load: reach.load * BigInt(neighbours.get(next)!.size),
        ids: [...reach.ids, next],
      };
      const old = open.get(next);
      if (!old || comesBefore(through, old)) open.set(next, through);
    }
  }
}

const firstOccurrence = (mention: GraphMention): GraphOccurrence | null =>
  [...mention.occurrences].sort((a, b) => a.sentence - b.sentence || a.start - b.start)[0] ?? null;

/** 길의 점 사이마다 무엇이 이었는지 */
export function pathSteps(index: GraphIndex, path: readonly string[]): PathStep[] {
  return path.slice(1).map((to, at): PathStep => {
    const from = path[at]!;
    const [heritage, entity] = index.heritage.has(from) ? [from, to] : [to, from];
    const mention = index.entities.has(entity)
      ? (index.mentionsOfHeritage.get(heritage) ?? []).find((item) => item.entity === entity)
      : undefined;
    if (mention) return { kind: "mention", from, to, heritage, entity, occurrence: firstOccurrence(mention) };
    // 이름이 끼지 않은 단계는 도형 관계다. 길을 만든 이웃 관계가 있으므로 반드시 찾는다.
    return { kind: "spatial", from, to, link: linkBetween(index, from, to)! };
  });
}

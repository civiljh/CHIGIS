import { describe, expect, it } from "vitest";
import { indexGraph } from "@/lib/graph/model";
import { findPath, pathSteps } from "@/lib/graph/path";
import { NAME, SITE, code, makeEntity, makeGraphResult, makeHeritage, makeMention, occurrencesOf } from "@/lib/graph/testing";

const index = indexGraph(makeGraphResult());

/** 유산 번호와 그 유산의 설명문에 나오는 이름들로 만든다. */
function made(sites: Record<number, readonly string[]>, near: readonly (readonly [number, number])[] = []) {
  const names = [...new Set(Object.values(sites).flat())];
  return indexGraph(
    makeGraphResult({
      heritage: Object.keys(sites).map((n) => makeHeritage(Number(n))),
      entities: names.map((id) => makeEntity(id)),
      sentences: {},
      mentions: Object.entries(sites).flatMap(([n, ids]) => ids.map((id) => makeMention(code(Number(n)), id, [], ["name"]))),
      relations: near.map(([a, b]) => ({ a: code(a), b: code(b), kind: "near" as const, value: 1 })),
    }),
  );
}

describe("길 찾기", () => {
  it("단계 수가 먼저다", () => {
    expect(findPath(index, SITE.pagoda, SITE.fort)).toEqual([SITE.pagoda, SITE.fort]);
    expect(findPath(index, SITE.pagoda, SITE.pavilion)).toEqual([SITE.pagoda, NAME.temple, SITE.pavilion]);
  });

  it("단계가 같으면 여러 곳에 이어진 이름을 덜 지난다", () => {
    const busy = "person:가"; // ID는 앞서지만 여러 유산에 나온다.
    const quiet = "person:하";
    const graph = made({ 1: [busy, quiet], 2: [busy, quiet], 3: [busy], 4: [busy] });
    expect(findPath(graph, code(1), code(2))).toEqual([code(1), quiet, code(2)]);
  });

  it("비용까지 같으면 ID가 앞서는 길이다", () => {
    const first = made({ 1: ["person:하", "person:가"], 2: ["person:하", "person:가"] });
    expect(findPath(first, code(1), code(2))).toEqual([code(1), "person:가", code(2)]);
    // 유산끼리도 같다.
    const spatial = made({ 1: [], 2: [], 3: [], 4: [] }, [
      [1, 3],
      [1, 2],
      [3, 4],
      [2, 4],
    ]);
    expect(findPath(spatial, code(1), code(4))).toEqual([code(1), code(2), code(4)]);
  });

  it("이어지지 않으면 null이고 같은 항목이면 그 점 하나다", () => {
    expect(findPath(index, SITE.pagoda, SITE.rock)).toBeNull();
    expect(findPath(index, SITE.rock, SITE.rock)).toEqual([SITE.rock]);
    expect(findPath(index, SITE.pagoda, "person:모르는이")).toBeNull();
    expect(findPath(index, "99999999999999999", SITE.pagoda)).toBeNull();
  });

  it("이름과 이름 사이는 유산을 거친다", () => {
    expect(findPath(index, NAME.king, NAME.monk)).toEqual([NAME.king, SITE.pagoda, NAME.monk]);
  });

  it("같은 쌍의 관계가 둘이어도 점 하나로 센다", () => {
    // 1과 2 사이에는 겹침과 안에 있음이 함께 있다. 이어진 점은 2와 3이 둘씩이라 코드가 앞선 2로 간다.
    const graph = indexGraph(
      makeGraphResult({
        heritage: [1, 2, 3, 4].map((n) => makeHeritage(n)),
        entities: [],
        sentences: {},
        mentions: [],
        relations: [
          { a: code(1), b: code(2), kind: "overlap", value: 5 },
          { a: code(2), b: code(1), kind: "inside", value: null },
          { a: code(1), b: code(3), kind: "near", value: 1 },
          { a: code(2), b: code(4), kind: "near", value: 1 },
          { a: code(3), b: code(4), kind: "near", value: 1 },
        ],
      }),
    );
    // 관계 수로 세면 2가 셋이 되어 3을 골랐을 것이다.
    expect(findPath(graph, code(1), code(4))).toEqual([code(1), code(2), code(4)]);
  });
});

describe("단계마다 무엇이 이었는지", () => {
  it("글의 단계는 처음 나온 곳을, 이름에만 나오면 null을 담는다", () => {
    const steps = pathSteps(index, [NAME.monk, SITE.fort]);
    expect(steps).toEqual([
      {
        kind: "mention",
        from: NAME.monk,
        to: SITE.fort,
        heritage: SITE.fort,
        entity: NAME.monk,
        occurrence: { sentence: 0, start: 0, end: 4, regnal_year: null, year: null, ok: null },
      },
    ]);
    expect(pathSteps(index, [SITE.relic, NAME.monk])[0]).toMatchObject({ kind: "mention", occurrence: null });
  });

  it("처음 나온 곳은 문장, 위치 순이다", () => {
    const sentences = ["가온왕 앞에 가온왕", "가온왕"];
    const reversed = makeMention(code(1), NAME.king, [...occurrencesOf(sentences, "가온왕")].reverse());
    const graph = indexGraph(
      makeGraphResult({
        heritage: [makeHeritage(1)],
        entities: [makeEntity(NAME.king)],
        sentences: { [code(1)]: sentences },
        mentions: [reversed],
        relations: [],
      }),
    );
    expect(pathSteps(graph, [code(1), NAME.king])[0]).toMatchObject({ occurrence: { sentence: 0, start: 0 } });
  });

  it("유산 사이의 단계는 앞 유산에서 본 도형 관계를 담는다", () => {
    expect(pathSteps(index, [SITE.tomb, SITE.pagoda])[0]).toMatchObject({
      kind: "spatial",
      link: { contains: true, overlapArea: 3240.7 },
    });
  });

  it("한 점뿐이면 단계가 없다", () => {
    expect(pathSteps(index, [SITE.pagoda])).toEqual([]);
  });
});

describe("긴 길", () => {
  it("이어진 점을 차례로 지난다", () => {
    const sites = Object.fromEntries(Array.from({ length: 6 }, (_, at) => [at + 1, []]));
    const chain = made(sites, [
      [1, 2],
      [2, 3],
      [3, 4],
      [4, 5],
      [5, 6],
    ]);
    expect(findPath(chain, code(1), code(6))).toEqual([1, 2, 3, 4, 5, 6].map((n) => code(n)));
  });
});

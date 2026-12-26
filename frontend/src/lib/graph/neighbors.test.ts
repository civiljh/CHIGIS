import { describe, expect, it } from "vitest";
import { indexGraph } from "@/lib/graph/model";
import {
  companionsOfEntity,
  faintLinks,
  heritageOfEntity,
  linkBetween,
  namesOfHeritage,
  spatialNeighbors,
  widespreadNames,
} from "@/lib/graph/neighbors";
import { NAME, SITE, code, makeEntity, makeGraphResult, makeHeritage, makeMention, occurrencesOf } from "@/lib/graph/testing";

const index = indexGraph(makeGraphResult());

describe("유산을 골랐을 때의 이웃", () => {
  it("이름은 설명문에 나온 횟수가 많은 순, 같으면 ID 순이다", () => {
    expect(namesOfHeritage(index, SITE.pagoda)).toEqual([
      { id: NAME.king, count: 2 },
      { id: NAME.monk, count: 1 },
      { id: NAME.farTemple, count: 1 },
      { id: NAME.temple, count: 1 },
      { id: NAME.book, count: 1 },
    ]);
    // 이름에만 나오면 횟수는 0이다.
    expect(namesOfHeritage(index, SITE.relic)).toEqual([{ id: NAME.monk, count: 0 }]);
    expect(namesOfHeritage(index, SITE.rock)).toEqual([]);
  });

  it("유산은 같은 구역, 겹침·안(넓은 순), 500m 안(가까운 순) 순이다", () => {
    const order = spatialNeighbors(index, SITE.pagoda).map((neighbor) => neighbor.code);
    expect(order).toEqual([
      SITE.stele,
      SITE.tomb,
      SITE.temple,
      SITE.academy,
      SITE.fort,
      ...Array.from({ length: 12 }, (_, at) => code(9 + at)),
      SITE.longName,
    ]);
  });

  it("한 쌍의 관계 둘은 한 줄로 합치고 방향을 기준 유산에서 본다", () => {
    const links = new Map(spatialNeighbors(index, SITE.pagoda).map((neighbor) => [neighbor.code, neighbor.link]));
    expect(links.get(SITE.tomb)).toEqual({ same: false, overlapArea: 3240.7, within: true, contains: false, distance: null });
    expect(links.get(SITE.temple)).toEqual({ same: false, overlapArea: 0.5, within: false, contains: true, distance: null });
    expect(links.get(SITE.stele)).toEqual({ same: true, overlapArea: 500, within: false, contains: false, distance: null });
    expect(links.get(SITE.academy)).toEqual({ same: false, overlapArea: null, within: false, contains: false, distance: 0 });
    // 반대쪽에서 보면 안과 품음이 바뀐다.
    expect(linkBetween(index, SITE.tomb, SITE.pagoda)).toMatchObject({ within: false, contains: true });
    expect(linkBetween(index, SITE.temple, SITE.pagoda)).toMatchObject({ within: true, contains: false });
    expect(linkBetween(index, SITE.rock, SITE.pagoda)).toBeNull();
  });

  it("같은 조건이면 코드 순이다", () => {
    const tied = indexGraph(
      makeGraphResult({
        heritage: [makeHeritage(1), makeHeritage(2), makeHeritage(3), makeHeritage(4)],
        mentions: [],
        sentences: {},
        relations: [
          { a: code(1), b: code(3), kind: "near", value: 5 },
          { a: code(1), b: code(2), kind: "near", value: 5 },
          { a: code(1), b: code(4), kind: "near", value: 4 },
        ],
      }),
    );
    expect(spatialNeighbors(tied, code(1)).map((neighbor) => neighbor.code)).toEqual([code(4), code(2), code(3)]);
  });
});

describe("이름을 골랐을 때의 이웃", () => {
  it("유산은 나온 횟수가 많은 순, 같으면 코드 순이다", () => {
    expect(heritageOfEntity(index, NAME.king).slice(0, 4)).toEqual([
      { id: SITE.pagoda, count: 2 },
      { id: SITE.tomb, count: 1 },
      { id: code(9), count: 1 },
      { id: code(10), count: 1 },
    ]);
    expect(heritageOfEntity(index, NAME.monk)).toEqual([
      { id: SITE.pagoda, count: 1 },
      { id: SITE.fort, count: 1 },
      { id: SITE.relic, count: 0 },
    ]);
  });

  it("함께 나온 이름은 같은 문장 수가 많은 순, 같으면 ID 순이다", () => {
    const first = ["가온왕과 나래대사와 시험용 기록이 나온다.", "가온왕과 먼마을사가 나오고 가온왕과 먼마을사가 또 나온다."];
    const second = ["가온왕과 나래대사가 나온다.", "시험용 가온사만 나온다."];
    const made = indexGraph(
      makeGraphResult({
        heritage: [makeHeritage(1), makeHeritage(2)],
        entities: [NAME.king, NAME.monk, NAME.farTemple, NAME.temple, NAME.book].map((id) => makeEntity(id)),
        sentences: { [code(1)]: first, [code(2)]: second },
        mentions: [
          makeMention(code(1), NAME.king, occurrencesOf(first, "가온왕")),
          makeMention(code(1), NAME.monk, occurrencesOf(first, "나래대사")),
          makeMention(code(1), NAME.book, occurrencesOf(first, "시험용 기록")),
          makeMention(code(1), NAME.farTemple, occurrencesOf(first, "먼마을사")),
          makeMention(code(2), NAME.king, occurrencesOf(second, "가온왕")),
          makeMention(code(2), NAME.monk, occurrencesOf(second, "나래대사")),
          makeMention(code(2), NAME.temple, occurrencesOf(second, "시험용 가온사")),
        ],
        relations: [],
      }),
    );
    // 나래대사는 두 문장, 먼마을사와 기록은 한 문장(한 문장에 두 번 나와도 하나), 가온사는 같은 문장에 없다.
    expect(companionsOfEntity(made, NAME.king)).toEqual([
      { id: NAME.monk, sentences: 2 },
      { id: NAME.farTemple, sentences: 1 },
      { id: NAME.book, sentences: 1 },
    ]);
  });

  it("왼쪽 이름이 오른쪽 유산에도 나오면 옅은 선을 잇는다", () => {
    expect(faintLinks(index, [NAME.monk, NAME.king], [SITE.tomb, SITE.fort, SITE.relic, SITE.rock])).toEqual([
      { name: NAME.king, heritage: SITE.tomb },
      { name: NAME.monk, heritage: SITE.fort },
      { name: NAME.monk, heritage: SITE.relic },
    ]);
    expect(faintLinks(index, [], [SITE.tomb])).toEqual([]);
  });
});

describe("여러 유산에 나오는 이름", () => {
  it("유산 수가 많은 순, 같으면 이름순이고 두 곳 이상만 담는다", () => {
    expect(widespreadNames(index, 10)).toEqual([
      { id: NAME.king, heritage: 10 },
      { id: NAME.monk, heritage: 3 },
      { id: NAME.temple, heritage: 3 },
      { id: NAME.farTemple, heritage: 2 },
      { id: NAME.book, heritage: 2 },
    ]);
    expect(widespreadNames(index, 2)).toHaveLength(2);
  });
});

import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import type { GraphResult } from "@/lib/api/graph";
import { indexGraph, loadGraph, nodeOf, allNodes } from "@/lib/graph/model";
import { NAME, SITE, code, makeEntity, makeGraphResult, makeHeritage, makeMention, occurrencesOf } from "@/lib/graph/testing";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const rejected = (result: GraphResult): ApiError => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  try {
    indexGraph(result);
  } catch (error) {
    expect(error).toBeInstanceOf(ApiError);
    return error as ApiError;
  }
  throw new Error("오류가 나지 않았습니다.");
};

/** 문장 하나와 이름 하나를 가진 가장 작은 자료 */
const tiny = (overrides: Partial<GraphResult> = {}): GraphResult =>
  makeGraphResult({
    heritage: [makeHeritage(1), makeHeritage(2)],
    entities: [makeEntity(NAME.king)],
    sentences: { [code(1)]: ["가온왕의 시험 문장"] },
    mentions: [makeMention(code(1), NAME.king, occurrencesOf(["가온왕의 시험 문장"], "가온왕"))],
    relations: [{ a: code(1), b: code(2), kind: "near", value: 10 }],
    ...overrides,
  });

describe("찾아보기 모양", () => {
  it("유산·이름마다 언급과 관계를 모은다", () => {
    const index = indexGraph(makeGraphResult());

    expect(index.heritage.get(SITE.tomb)?.name).toBe("시험용 나래 고분");
    expect(index.mentionsOfEntity.get(NAME.monk)?.map((mention) => mention.heritage)).toEqual([
      SITE.pagoda,
      SITE.fort,
      SITE.relic,
    ]);
    // 한 쌍의 관계 둘을 양쪽 유산에서 모두 찾는다.
    expect(index.relationsOfHeritage.get(SITE.tomb)).toHaveLength(3);
    expect(index.sentencesOf(SITE.pagoda)).toHaveLength(3);
  });

  it("이름에만 나온 언급뿐인 유산은 문장 목록이 비어 있고 오류가 아니다", () => {
    const index = indexGraph(makeGraphResult());
    expect(index.sentencesOf(SITE.relic)).toEqual([]);
    expect(index.mentionsOfHeritage.get(SITE.relic)?.map((mention) => mention.entity)).toEqual([NAME.monk]);
  });

  it.each<[string, GraphResult, string]>([
    ["없는 유산의 언급", tiny({ mentions: [makeMention(code(9), NAME.king, [])] }), "mentions[0].heritage"],
    ["없는 이름의 언급", tiny({ mentions: [makeMention(code(1), NAME.monk, [])] }), "mentions[0].entity"],
    [
      "없는 문장 번호",
      tiny({ mentions: [makeMention(code(1), NAME.king, [{ sentence: 1, start: 0, end: 3, regnal_year: null, year: null, ok: null }])] }),
      "mentions[0].occurrences[0].sentence",
    ],
    [
      "문장이 없는 유산의 문장",
      tiny({ mentions: [makeMention(code(2), NAME.king, [{ sentence: 0, start: 0, end: 3, regnal_year: null, year: null, ok: null }])] }),
      "mentions[0].occurrences[0].sentence",
    ],
    [
      "문장 밖에서 끝남",
      tiny({ mentions: [makeMention(code(1), NAME.king, [{ sentence: 0, start: 8, end: 12, regnal_year: null, year: null, ok: null }])] }),
      "mentions[0].occurrences[0].end",
    ],
    [
      "빈 표시",
      tiny({ mentions: [makeMention(code(1), NAME.king, [{ sentence: 0, start: 2, end: 2, regnal_year: null, year: null, ok: null }])] }),
      "mentions[0].occurrences[0].end",
    ],
    [
      "같은 (유산, 이름) 두 번",
      tiny({ mentions: [makeMention(code(1), NAME.king, []), makeMention(code(1), NAME.king, [])] }),
      "mentions[1]",
    ],
    ["없는 유산의 관계(a)", tiny({ relations: [{ a: code(9), b: code(2), kind: "near", value: 1 }] }), "relations[0].a"],
    ["없는 유산의 관계(b)", tiny({ relations: [{ a: code(1), b: code(9), kind: "near", value: 1 }] }), "relations[0].b"],
    ["자기 자신과의 관계", tiny({ relations: [{ a: code(1), b: code(1), kind: "near", value: 1 }] }), "relations[0].b"],
    ["없는 유산의 문장 목록", tiny({ sentences: { [code(9)]: ["글"] } }), "sentences"],
    ["같은 코드의 유산", tiny({ heritage: [makeHeritage(1), makeHeritage(1)] }), "heritage[1]"],
    ["같은 ID의 이름", tiny({ entities: [makeEntity(NAME.king), makeEntity(NAME.king)] }), "entities[1]"],
  ])("%s는 조용히 빼지 않고 형식 오류다", (_name, result, path) => {
    expect(rejected(result)).toMatchObject({ kind: "format", path });
  });

  it("글자 위치는 코드 포인트로 센다", () => {
    const sentence = "𠮷 가온왕";
    const at = (start: number, end: number) =>
      tiny({
        sentences: { [code(1)]: [sentence] },
        mentions: [makeMention(code(1), NAME.king, [{ sentence: 0, start, end, regnal_year: null, year: null, ok: null }])],
      });
    expect(() => indexGraph(at(2, 5))).not.toThrow();
    expect(rejected(at(2, 6))).toMatchObject({ path: "mentions[0].occurrences[0].end" });
  });

  it("코드나 ID로 항목을 찾고 모든 항목을 모은다", () => {
    const index = indexGraph(makeGraphResult());
    expect(nodeOf(index, SITE.tomb)).toEqual({ id: SITE.tomb, kind: "heritage", name: "시험용 나래 고분" });
    expect(nodeOf(index, NAME.temple)).toEqual({ id: NAME.temple, kind: "temple", name: "시험용 가온사" });
    expect(nodeOf(index, "person:모르는이")).toBeNull();
    expect(allNodes(index)).toHaveLength(index.heritage.size + index.entities.size);
  });
});

describe("관계 자료 읽기", () => {
  it("만들지 않았으면 index가 없다", async () => {
    stubFetch({ "/api/v1/graph": () => jsonResponse({ available: false, result: null }) });
    await expect(loadGraph({})).resolves.toEqual({ available: false, index: null });
  });

  it("받은 결과를 찾아보기 모양으로 바꾼다", async () => {
    stubFetch({ "/api/v1/graph": () => jsonResponse({ available: true, result: makeGraphResult() }) });
    const data = await loadGraph({});
    expect(data.available && data.index.heritage.size).toBe(22);
  });

  it("가리키는 것이 어긋나면 형식 오류로 끝난다", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const result = makeGraphResult({ mentions: [makeMention(code(99), NAME.king, [])] });
    stubFetch({ "/api/v1/graph": () => jsonResponse({ available: true, result }) });
    await expect(loadGraph({})).rejects.toMatchObject({ kind: "format", path: "mentions[0].heritage" });
  });
});

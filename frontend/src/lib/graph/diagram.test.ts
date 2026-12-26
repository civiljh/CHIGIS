import { describe, expect, it } from "vitest";
import { diagramOf } from "@/lib/graph/diagram";
import { indexGraph, nodeOf } from "@/lib/graph/model";
import { NAME, SITE, code, makeGraphResult } from "@/lib/graph/testing";

const index = indexGraph(makeGraphResult());
const of = (id: string) => diagramOf(index, nodeOf(index, id)!);

describe("유산을 골랐을 때의 그림", () => {
  it("왼쪽은 이름(글의 선), 오른쪽은 유산이며 선의 모양과 잰 값이 있다", () => {
    const diagram = of(SITE.pagoda);
    expect(diagram.left.map((row) => [row.node.name, row.line, row.measure])).toEqual([
      ["가온왕", "text", null],
      ["나래대사", "text", null],
      ["먼마을사", "text", null],
      ["시험용 가온사", "text", null],
      ["시험용 기록", "text", null],
    ]);
    expect(diagram.right.slice(0, 5).map((row) => [row.node.id, row.line, row.measure])).toEqual([
      [SITE.stele, "shared", "같은 구역 · 겹침 500㎡"],
      [SITE.tomb, "shared", "겹침 3,240㎡ · 안에 있음"],
      [SITE.temple, "shared", "겹침 1㎡ 미만 · 품고 있음"],
      [SITE.academy, "near", "맞닿음"],
      [SITE.fort, "near", "120m"],
    ]);
    expect(diagram.right).toHaveLength(18);
    expect(diagram.hasContainment).toBe(true);
  });

  it("왼쪽 이름이 오른쪽 유산에도 나오면 옅은 선이 있다", () => {
    const { faint } = of(SITE.pagoda);
    expect(faint).toContainEqual({ name: NAME.king, heritage: SITE.tomb });
    expect(faint).toContainEqual({ name: NAME.monk, heritage: SITE.fort });
    expect(faint).toContainEqual({ name: NAME.book, heritage: SITE.longName });
    expect(faint).not.toContainEqual({ name: NAME.monk, heritage: SITE.tomb });
  });

  it("관계가 없으면 두 쪽이 비고 선도 없다", () => {
    expect(of(SITE.rock)).toEqual({ left: [], right: [], faint: [], hasContainment: false });
  });
});

describe("이름을 골랐을 때의 그림", () => {
  it("왼쪽은 함께 나온 이름, 오른쪽은 나오는 유산이며 선은 모두 글의 관계다", () => {
    const diagram = of(NAME.king);
    expect(diagram.left.map((row) => row.node.id)).toEqual([NAME.monk, NAME.temple, NAME.book]);
    expect(diagram.right.slice(0, 3).map((row) => [row.node.id, row.line, row.measure])).toEqual([
      [SITE.pagoda, "text", "2번 나옴"],
      [SITE.tomb, "text", "1번 나옴"],
      [code(9), "text", "1번 나옴"],
    ]);
    expect(diagram.right).toHaveLength(10);
    expect(diagram.hasContainment).toBe(false);
  });

  it("유산 이름에만 나오면 횟수 대신 그렇게 적는다", () => {
    expect(of(NAME.monk).right.find((row) => row.node.id === SITE.relic)?.measure).toBe("유산 이름에 들어 있음");
  });
});

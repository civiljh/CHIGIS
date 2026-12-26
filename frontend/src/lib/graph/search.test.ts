import { describe, expect, it } from "vitest";
import type { NodeRef } from "@/lib/graph/model";
import { searchNodes } from "@/lib/graph/search";

const node = (id: string, name: string, kind: NodeRef["kind"] = "heritage"): NodeRef => ({ id, kind, name });

const NODES = [
  node("3", "시험 서원의 가온왕 비"),
  node("2", "가온왕 릉", "heritage"),
  node("person:가온왕", "가온왕", "person"),
  node("temple:가온사", "가온사", "temple"),
  node("text:가온 기록", "가온 기록", "text"),
  node("1", "가온왕 릉"),
];

const ids = (found: NodeRef[]) => found.map((item) => item.id);

describe("이름 찾기", () => {
  it("앞에서부터 맞는 것 먼저, 그다음 이름순, ID 순이다", () => {
    expect(ids(searchNodes(NODES, "가온왕", "all"))).toEqual(["person:가온왕", "1", "2", "3"]);
  });

  it("앞뒤 공백과 띄어쓰기를 무시한다", () => {
    expect(ids(searchNodes(NODES, "  가 온왕릉 ", "all"))).toEqual(["1", "2"]);
    expect(ids(searchNodes(NODES, "가온기록", "all"))).toEqual(["text:가온 기록"]);
  });

  it("나눠 쓴 글자(NFD)도 NFC로 맞춰 찾는다", () => {
    expect(ids(searchNodes(NODES, "가온사".normalize("NFD"), "all"))).toEqual(["temple:가온사"]);
  });

  it("종류로 거른다", () => {
    expect(ids(searchNodes(NODES, "가온", "person"))).toEqual(["person:가온왕"]);
    expect(ids(searchNodes(NODES, "가온", "temple"))).toEqual(["temple:가온사"]);
    expect(ids(searchNodes(NODES, "가온", "text"))).toEqual(["text:가온 기록"]);
    expect(ids(searchNodes(NODES, "가온", "heritage"))).toEqual(["1", "2", "3"]);
  });

  it("빈 글자면 모두 이름순이고, 맞는 것이 없으면 비어 있다", () => {
    expect(ids(searchNodes(NODES, "", "all"))).toEqual(["text:가온 기록", "temple:가온사", "person:가온왕", "1", "2", "3"]);
    expect(searchNodes(NODES, "없는이름", "all")).toEqual([]);
  });
});

describe("영어 이름", () => {
  const translated: NodeRef[] = [{ id: "1", kind: "heritage", name: "Test Tomb", nameKo: "가온왕 릉" }];

  it("대소문자를 가리지 않고, 함께 받은 한국어 이름으로도 찾는다", () => {
    expect(ids(searchNodes(translated, "test tomb", "all"))).toEqual(["1"]);
    expect(ids(searchNodes(translated, "TOMB", "all"))).toEqual(["1"]);
    expect(ids(searchNodes(translated, "가온왕릉", "all"))).toEqual(["1"]);
  });
});

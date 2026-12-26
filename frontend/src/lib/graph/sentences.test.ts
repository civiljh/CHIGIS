import { describe, expect, it } from "vitest";
import { indexGraph } from "@/lib/graph/model";
import { marksOf, sentencesWith, splitSentence, type Mark } from "@/lib/graph/sentences";
import { NAME, SITE, makeGraphResult } from "@/lib/graph/testing";

const index = indexGraph(makeGraphResult());

const mark = (entity: string, start: number, end: number, mismatch = false): Mark => ({ entity, start, end, mismatch });

const text = (segments: ReturnType<typeof splitSentence>) => segments.map((segment) => segment.text).join("");

describe("문장 나누기", () => {
  it("이름과 나머지 글로 나누고 이으면 원래 문장이다", () => {
    const sentence = "가온왕이 나래대사를 만났다.";
    const segments = splitSentence(sentence, [mark(NAME.monk, 5, 9), mark(NAME.king, 0, 3)], null);
    expect(segments).toEqual([
      { text: "가온왕", entity: NAME.king, mismatch: false },
      { text: "이 ", entity: null, mismatch: false },
      { text: "나래대사", entity: NAME.monk, mismatch: false },
      { text: "를 만났다.", entity: null, mismatch: false },
    ]);
    expect(text(segments)).toBe(sentence);
  });

  it("표시가 없으면 문장 하나 그대로다", () => {
    expect(splitSentence("시험 문장", [], null)).toEqual([{ text: "시험 문장", entity: null, mismatch: false }]);
  });

  it("맞닿은 표시는 따로 둔다", () => {
    expect(splitSentence("가온왕나래대사", [mark(NAME.king, 0, 3), mark(NAME.monk, 3, 7)], null)).toEqual([
      { text: "가온왕", entity: NAME.king, mismatch: false },
      { text: "나래대사", entity: NAME.monk, mismatch: false },
    ]);
    // 같은 이름이 맞닿아도 표시마다 나눈다.
    expect(splitSentence("가온왕가온왕", [mark(NAME.king, 0, 3), mark(NAME.king, 3, 6)], null)).toHaveLength(2);
  });

  it("겹치면 긴 표시가, 고른 이름이 있으면 고른 이름이 이긴다", () => {
    const marks = [mark(NAME.king, 0, 7), mark(NAME.monk, 3, 7)];
    expect(splitSentence("가온왕나래대사", marks, null)).toEqual([
      { text: "가온왕나래대사", entity: NAME.king, mismatch: false },
    ]);
    expect(splitSentence("가온왕나래대사", marks, NAME.monk)).toEqual([
      { text: "가온왕", entity: NAME.king, mismatch: false },
      { text: "나래대사", entity: NAME.monk, mismatch: false },
    ]);
  });

  it("연표와 맞지 않는 표시는 그 끝에서 한 번만 알린다", () => {
    const segments = splitSentence("가온왕 때의 시험", [mark(NAME.king, 0, 3, true)], null);
    expect(segments.map((segment) => segment.mismatch)).toEqual([true, false]);
  });

  it("코드 포인트 위치를 글자 그대로 자른다", () => {
    expect(splitSentence("𠮷 가온왕", [mark(NAME.king, 2, 5)], null)).toEqual([
      { text: "𠮷 ", entity: null, mismatch: false },
      { text: "가온왕", entity: NAME.king, mismatch: false },
    ]);
  });
});

describe("유산의 문장", () => {
  it("문장에 나온 이름과 위치를 모은다", () => {
    expect(marksOf(index, SITE.tomb, 0)).toEqual([mark(NAME.king, 0, 3, true)]);
    expect(marksOf(index, SITE.pagoda, 0).map((item) => item.entity)).toEqual([NAME.king, NAME.monk, NAME.temple]);
    expect(marksOf(index, SITE.pagoda, 9)).toEqual([]);
  });

  it("그 이름이 나온 문장 번호를 차례로 준다", () => {
    expect(sentencesWith(index, SITE.pagoda, NAME.king)).toEqual([0, 1]);
    expect(sentencesWith(index, SITE.pagoda, NAME.farTemple)).toEqual([2]);
    expect(sentencesWith(index, SITE.relic, NAME.monk)).toEqual([]);
    expect(sentencesWith(index, SITE.rock, NAME.king)).toEqual([]);
  });
});

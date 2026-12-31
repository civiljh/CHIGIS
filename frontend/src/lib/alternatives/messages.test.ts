import { describe, expect, it } from "vitest";
import { alternativeEn } from "./messages.en";
import { alternativeKo } from "./messages.ko";

interface Leaf {
  path: string;
  kind: string;
  sentence: string;
}

/** 함수에는 서로 다른 수를 넣어 만든 문장 */
function leaves(node: unknown, path: string): Leaf[] {
  if (typeof node === "string") return [{ path, kind: "string", sentence: node }];
  if (typeof node === "function") {
    const make = node as (...args: unknown[]) => unknown;
    const args = Array.from({ length: make.length }, (_, index) => String(index + 2));
    return [{ path, kind: `function(${make.length})`, sentence: String(make(...args)) }];
  }
  return Object.entries(node as object).flatMap(([key, value]) => leaves(value, `${path}.${key}`));
}

const korean = leaves(alternativeKo, "alternative");
const english = leaves(alternativeEn, "alternative");
const shape = (list: readonly Leaf[]) => list.map(({ path, kind }) => `${path}: ${kind}`);
/** 서버의 글을 그대로 옮긴 자리(시험용 응답과 견주는 시험이 따로 있다) */
const SERVER = /^alternative\.(warnings|opinions|checks|types|levels)\b/;

describe("개발 대안 비교의 사전", () => {
  it("두 언어의 모양이 같고 빈 문장이 없으며 영어에 한글이 없다", () => {
    expect(shape(english)).toEqual(shape(korean));
    for (const { path, sentence } of [...korean, ...english]) expect(sentence.trim(), path).not.toBe("");
    expect(english.filter(({ sentence }) => /[가-힣ㄱ-ㅎㅏ-ㅣ]/.test(sentence))).toEqual([]);
  });

  it("화면이 지은 글에 순위·추천·판단으로 읽히는 말과 확률·정확도가 없다", () => {
    for (const { path, sentence } of korean) {
      if (SERVER.test(path)) continue;
      expect(sentence, path).not.toMatch(/최적|추천|안전|적합|우승|승자|총점|합계 점수|종합 점수|확률|정확도|순위(?!\()/);
    }
    for (const { path, sentence } of english) {
      if (SERVER.test(path)) continue;
      expect(sentence, path).not.toMatch(/\b(safe|safest|accurate|accuracy|probability|recommended|optimal|best|winner|rank)/i);
    }
  });
});

import { describe, expect, it } from "vitest";
import { compareKo as compareMessages } from "./messages.ko";

/** 함수로 만드는 문구는 받는 개수만큼 예시 값을 넣어 모은다. */
function collect(value: unknown, path: string): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") {
    const make = value as (...args: string[]) => string;
    return collect(make(...Array.from({ length: make.length }, (_, index) => String(index + 1))), path);
  }
  if (typeof value === "object" && value !== null) {
    return Object.entries(value).flatMap(([key, item]) => collect(item, `${path}.${key}`));
  }
  return [];
}

const strings = collect(compareMessages, "compareMessages");

describe("구역 비교의 문구", () => {
  it("비어 있거나 앞뒤 공백이 없다", () => {
    // 묶인 문구와 함수로 만드는 문구까지 모였는지 먼저 본다.
    expect(strings.map(([path]) => path)).toEqual(
      expect.arrayContaining([
        "compareMessages.disclaimer",
        "compareMessages.picker.full",
        "compareMessages.notices.area",
        "compareMessages.rows.typeRisk",
        "compareMessages.values.nearbyCount",
      ]),
    );
    for (const [path, text] of strings) {
      expect(text.trim(), path).not.toBe("");
      expect(text, path).toBe(text.trim());
    }
  });

  it("순위, 추천, 합친 점수, 승자를 가리키는 말을 쓰지 않는다", () => {
    for (const [path, text] of strings) {
      // 위험도 묶음의 읽는 법은 점수가 경주시 안의 순위라는 뜻이라 예외다(보고서와 같은 문장).
      if (path === "compareMessages.riskHint") continue;
      expect(text, path).not.toMatch(/순위(?! 의견)|추천|우승|승자|더 안전|더 적합|가장 좋|총점|합산|종합 점수/);
    }
  });

  it("판단으로 읽히는 말(허가, 적합, 안전)과 확률·정확도를 쓰지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/허가|적합|안전|확률|정확도|적중률/);
  });

  it("개발 용어와 이모지를 쓰지 않는다", () => {
    for (const [path, text] of strings) {
      expect(text, path).not.toMatch(/\bAPI\b|JSON|\bnull\b|undefined|NaN/i);
      expect(text, path).not.toMatch(/[\p{Emoji_Presentation}\u{FE0F}]/u);
    }
  });
});

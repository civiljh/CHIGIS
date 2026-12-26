import { describe, expect, it } from "vitest";
import { reportKo as reportMessages } from "./messages.ko";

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

const strings = collect(reportMessages, "reportMessages");

describe("보고서의 문구", () => {
  it("비어 있거나 앞뒤 공백이 없다", () => {
    expect(strings.length).toBeGreaterThan(80);
    for (const [path, text] of strings) {
      expect(text.trim(), path).not.toBe("");
      expect(text, path).toBe(text.trim());
    }
  });

  it("판단으로 읽히는 말(허가, 적합, 안전)을 쓰지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/허가|적합|안전/);
  });

  it("점수를 확률, 정확도, 적중률로 부르지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/확률|정확도|적중률/);
  });

  it("세 지표를 합친 말, 공문서처럼 보이는 말, 개발 용어, 이모지를 쓰지 않는다", () => {
    for (const [path, text] of strings) {
      expect(text, path).not.toMatch(/종합 점수|직인|문서번호/);
      expect(text, path).not.toMatch(/\bAPI\b|JSON|\bnull\b|undefined|NaN/i);
      expect(text, path).not.toMatch(/[\p{Emoji_Presentation}\u{FE0F}]/u);
    }
  });
});

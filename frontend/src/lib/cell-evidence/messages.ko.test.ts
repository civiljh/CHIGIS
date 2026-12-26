import { describe, expect, it } from "vitest";
import { evidenceKo as evidenceMessages } from "@/lib/cell-evidence/messages.ko";

/** 문장을 만드는 함수는 시험 값을 넣어 문장을 만든 뒤 검사한다. */
function collectStrings(value: unknown, path = "messages"): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") {
    return collectStrings((value as (...args: string[]) => unknown)("1", "2", "3", "4"), `${path}()`);
  }
  if (typeof value === "object" && value !== null) {
    return Object.entries(value).flatMap(([key, item]) => collectStrings(item, `${path}.${key}`));
  }
  return [];
}

const strings = collectStrings(evidenceMessages);

describe("근거 화면과 검증 안내 문구", () => {
  it("문구가 비어 있거나 앞뒤 공백이 없다", () => {
    expect(strings.length).toBeGreaterThan(60);
    for (const [path, text] of strings) {
      expect(text.trim(), path).not.toBe("");
      expect(text, path).toBe(text.trim());
    }
  });

  it("점수를 확률이나 정확도로 부르지 않고 적중률이라고 하지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/확률|정확도|적중/);
  });

  it("모델 비교를 성능이 좋아졌다는 말로 적지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/성능|향상/);
  });

  it("유적이 있다거나 안전하다고 단정하는 말을 쓰지 않는다", () => {
    for (const [path, text] of strings) expect(text, path).not.toMatch(/유적 있음|유적 없음|안전|위험 지역/);
  });

  it("개발 용어와 이모지를 쓰지 않는다", () => {
    for (const [path, text] of strings) {
      expect(text, path).not.toMatch(/\b(API|JSON|null|meta|cell)\b/i);
      expect(/[\p{Emoji_Presentation}\u{FE0F}]/u.test(text), path).toBe(false);
    }
  });
});

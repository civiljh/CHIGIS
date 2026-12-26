import { describe, expect, it } from "vitest";
import { messagesKo as messages } from "@/lib/messages.ko";

function collectStrings(value: unknown, path = "messages"): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (Array.isArray(value)) return value.flatMap((item, index) => collectStrings(item, `${path}[${index}]`));
  if (typeof value === "object" && value !== null) {
    return Object.entries(value).flatMap(([key, item]) => collectStrings(item, `${path}.${key}`));
  }
  return [];
}

const strings = collectStrings(messages);

describe("화면 문구", () => {
  it("문구가 비어 있거나 앞뒤 공백이 없다", () => {
    expect(strings.length).toBeGreaterThan(50);
    for (const [path, text] of strings) {
      expect(text.trim(), path).not.toBe("");
      expect(text, path).toBe(text.trim());
    }
  });

  it("이모지를 쓰지 않는다(출처 표기의 ©는 이모지가 아니다)", () => {
    for (const [path, text] of strings) {
      expect(/[\p{Emoji_Presentation}\u{FE0F}]/u.test(text), path).toBe(false);
    }
  });

  it("영문 대문자 소제목을 쓰지 않는다(제품 이름 CHIGIS는 예외)", () => {
    for (const [path, text] of strings) {
      if (path === "messages.app.name") continue;
      expect(/^[A-Z][A-Z\s]+$/.test(text), path).toBe(false);
    }
  });

  it("아직 없는 기능을 '준비 중'으로 알리지 않는다", () => {
    for (const [path, text] of strings) {
      expect(text, path).not.toMatch(/준비 중|곧 제공|Coming soon/i);
    }
  });

  it("위험도를 확률이나 정확도로 표현하지 않는다(부정하는 문장만 허용)", () => {
    for (const [path, text] of strings) {
      if (/확률|정확도/.test(text)) {
        expect(text, path).toMatch(
          /(확률이나 정확도가 아닙니다|정확하다는 뜻이 아닙니다|발견 확률이 아닙니다|위치 정확도가 아닙니다)/,
        );
      }
    }
  });

  it("지도 안내 문구는 지도 조작 방법을 알려 준다", () => {
    expect(messages.map.description).toContain("방향키");
    expect(messages.map.description).toContain("확대");
  });
});

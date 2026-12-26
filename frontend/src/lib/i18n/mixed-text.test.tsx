import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mixedText } from "./mixed-text";

function koreanParts(sentence: string): { all: string; korean: string[] } {
  const { container } = render(<p>{mixedText(sentence, "en")}</p>);
  return {
    all: container.textContent ?? "",
    korean: [...container.querySelectorAll('[lang="ko"]')].map((node) => node.textContent ?? ""),
  };
}

describe("영어 문장 속의 한국어", () => {
  it("주소와 예시를 통째로 감싸고 문장은 그대로 둔다", () => {
    const sentence = "Enter a road address such as ‘첨성로 140-25’, a lot number such as ‘황남동 118-4’.";

    const { all, korean } = koreanParts(sentence);

    expect(all).toBe(sentence);
    expect(korean).toEqual(["첨성로 140-25", "황남동 118-4"]);
  });

  it("번호가 붙은 도로와 읍·리 이름도 한 덩어리다", () => {
    expect(koreanParts("Filled in with ‘감포읍 감포로2길 5’.").korean).toEqual(["감포읍 감포로2길 5"]);
    expect(koreanParts("The extent of 감포읍 전촌리.").korean).toEqual(["감포읍 전촌리"]);
  });

  it("한글이 없는 문장은 아무것도 감싸지 않는다", () => {
    expect(koreanParts("Showing 10 of 361 addresses.").korean).toEqual([]);
  });

  it("한국어 화면에서는 문장을 그대로 준다", () => {
    expect(mixedText("주소 ‘첨성로 140-25’", "ko")).toBe("주소 ‘첨성로 140-25’");
  });
});

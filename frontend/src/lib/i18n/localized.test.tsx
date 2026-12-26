import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { INITIAL_LANGUAGE, currentLanguage, setLanguage, useLanguage } from "./language";
import { localized } from "./localized";

const ko = {
  title: "제목",
  count: (count: number) => `${count}개`,
  group: { label: "이름", pair: (first: string, second: string) => `${first}와 ${second}` },
  list: ["가", "나"],
};
const en = {
  title: "Title",
  count: (count: number) => `${count} items`,
  group: { label: "Name", pair: (first: string, second: string) => `${first} and ${second}` },
  list: ["a", "b"],
};
const messages = localized(ko, en);
// 묶음과 함수는 파일 맨 위에서 잡아 두어도 그때그때의 언어를 따라야 한다.
const group = messages.group;
const count = messages.count;

afterEach(() => setLanguage("ko"));

describe("언어", () => {
  it("화면의 처음 값은 영어이고, 시험은 한국어로 맞춰 둔다", () => {
    expect(INITIAL_LANGUAGE).toBe("en");
    expect(currentLanguage()).toBe("ko");
    expect(messages.title).toBe("제목");
  });

  it("값을 읽는 순간의 언어로 주고, 잡아 둔 묶음과 함수도 따라 바뀐다", () => {
    setLanguage("en");

    expect(messages.title).toBe("Title");
    expect(group.label).toBe("Name");
    expect(group.pair("x", "y")).toBe("x and y");
    expect(count(2)).toBe("2 items");
    expect(messages.list).toEqual(["a", "b"]);

    setLanguage("ko");

    expect(messages.title).toBe("제목");
    expect(group.label).toBe("이름");
    expect(group.pair("x", "y")).toBe("x와 y");
    expect(count(2)).toBe("2개");
  });

  it("열쇠는 한국어 묶음과 같다", () => {
    expect(Object.keys(messages)).toEqual(Object.keys(ko));
    expect(Object.keys(messages.group)).toEqual(Object.keys(ko.group));
  });

  it("언어를 바꾸면 useLanguage를 쓰는 화면이 다시 그려진다", () => {
    function Title() {
      const language = useLanguage();
      return (
        <p>
          {language}: {messages.title}
        </p>
      );
    }
    render(<Title />);
    expect(screen.getByText("ko: 제목")).toBeInTheDocument();

    act(() => setLanguage("en"));

    expect(screen.getByText("en: Title")).toBeInTheDocument();
  });

  it("영어 묶음에 열쇠가 빠지거나 함수 모양이 다르면 형식 오류다", () => {
    // 부르지 않고 형식만 확인한다.
    const missing = () =>
      // @ts-expect-error 열쇠가 빠졌다.
      localized(ko, { title: "Title" });
    const wrong = () =>
      // @ts-expect-error 함수의 인자가 다르다.
      localized(ko, { ...en, count: (name: string) => name });
    expect([missing, wrong]).toHaveLength(2);
  });
});

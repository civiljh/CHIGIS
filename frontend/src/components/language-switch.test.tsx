import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { LANGUAGE_STORAGE_KEY, currentLanguage } from "@/lib/i18n/language";
import { LanguageSwitch } from "./language-switch";
import { LanguageSync } from "./language-sync";

const toggle = () => screen.getByRole("switch", { name: "EN KO 한국어 (Korean)" });

afterEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-language-pending");
  document.documentElement.removeAttribute("lang");
});

describe("언어 스위치", () => {
  it("켜짐은 한국어다. 이름은 언어가 바뀌어도 같고, 글에는 lang=ko를 붙인다", async () => {
    const user = userEvent.setup();
    render(<LanguageSwitch />);
    expect(toggle()).toHaveAttribute("aria-checked", "true");
    expect(toggle()).toHaveAttribute("lang", "ko");
    expect(screen.getByRole("status")).toBeEmptyDOMElement();

    await user.click(toggle());

    expect(currentLanguage()).toBe("en");
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe("en");
    expect(toggle()).toHaveAttribute("aria-checked", "false");
    expect(screen.getByRole("status")).toHaveTextContent("Language: English");

    // 자판(스페이스, 엔터)으로도 바꾼다.
    await user.keyboard(" ");
    expect(currentLanguage()).toBe("ko");
    expect(screen.getByRole("status")).toHaveTextContent("언어: 한국어");
    await user.keyboard("{Enter}");
    expect(currentLanguage()).toBe("en");
    expect(toggle()).toHaveFocus();
  });
});

describe("저장해 둔 언어 맞추기", () => {
  it.each([
    ["en", "en"],
    ["ko", "ko"],
    [null, "ko"],
  ] as const)("저장한 값이 %s이면 %s 화면이고, <html lang>을 맞추며 감춤 표시를 뗀다", (stored, expected) => {
    if (stored) window.localStorage.setItem(LANGUAGE_STORAGE_KEY, stored);
    document.documentElement.setAttribute("data-language-pending", "");

    render(<LanguageSync />);

    expect(currentLanguage()).toBe(expected);
    expect(document.documentElement).toHaveAttribute("lang", expected);
    expect(document.documentElement).not.toHaveAttribute("data-language-pending");
  });
});

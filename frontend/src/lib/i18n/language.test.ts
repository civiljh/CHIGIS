import { afterEach, describe, expect, it, vi } from "vitest";
import {
  LANGUAGE_STORAGE_KEY,
  chooseLanguage,
  currentLanguage,
  onLanguageChange,
  readStoredLanguage,
  setLanguage,
} from "./language";

afterEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("고른 언어 기억하기", () => {
  it("고르면 바꾸고 저장하며, 저장한 값을 다시 읽는다", () => {
    chooseLanguage("en");

    expect(currentLanguage()).toBe("en");
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe("en");
    expect(readStoredLanguage()).toBe("en");

    chooseLanguage("ko");
    expect(readStoredLanguage()).toBe("ko");
  });

  it("지금 언어만 바꾸는 것은 저장하지 않는다", () => {
    setLanguage("en");

    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBeNull();
    expect(readStoredLanguage()).toBeNull();
  });

  it("알 수 없는 값은 없는 것으로 본다", () => {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, "fr");
    expect(readStoredLanguage()).toBeNull();
  });

  it("저장소를 쓸 수 없어도 바꾸기는 된다", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("막힘", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("막힘", "SecurityError");
    });

    chooseLanguage("en");

    expect(currentLanguage()).toBe("en");
    expect(readStoredLanguage()).toBeNull();
  });
});

describe("onLanguageChange", () => {
  it("언어가 바뀔 때만 부르고, 그만 들으면 부르지 않는다", () => {
    const listener = vi.fn();
    const stop = onLanguageChange(listener);

    setLanguage("ko");
    expect(listener).not.toHaveBeenCalled();
    setLanguage("en");
    expect(listener).toHaveBeenCalledExactlyOnceWith("en");

    stop();
    setLanguage("ko");
    expect(listener).toHaveBeenCalledTimes(1);
  });
});

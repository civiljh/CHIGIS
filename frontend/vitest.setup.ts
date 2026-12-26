import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";
import { setLanguage } from "@/lib/i18n/language";

// 화면의 처음 언어는 영어지만 단위 시험은 한국어로 돈다. 시험 파일이 글자를 읽기 전에 맞추고, 시험마다 다시 맞춘다.
setLanguage("ko");
beforeEach(() => setLanguage("ko"));

afterEach(() => {
  cleanup();
});

"use client";

/**
 * 서버가 준 글. 분석 결과처럼 언어를 아는 글은 화면과 다르면 그 언어의 `lang`을 붙이고,
 * 영어 화면에 남은 한국어(서버가 옮기지 못한 글, 원문)는 `lang="ko"`로 감싼다.
 */
import { createContext, useContext } from "react";
import { useLanguage, type Language } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";

/** 이 아래 서버 글의 언어. 모르면 정하지 않는다. */
export const ServerLanguage = createContext<Language | undefined>(undefined);

export function ServerText({ children }: { children: string }) {
  const language = useLanguage();
  const from = useContext(ServerLanguage);
  if (from !== undefined && from !== language) return <span lang={from}>{children}</span>;
  return <>{mixedText(children, language)}</>;
}

/** 서버 글을 문자열로만 넘길 수 있는 곳에 붙일 `lang`. 화면의 언어와 같으면 없다. */
export function useServerLang(): Language | undefined {
  const language = useLanguage();
  const from = useContext(ServerLanguage);
  return from === language ? undefined : from;
}

/** 영어 화면에서 서버 글도 영어인지. 비공식 영어 이름 안내는 이때만 보인다. */
export function useEnglishServerText(): boolean {
  const language = useLanguage();
  const from = useContext(ServerLanguage);
  return language === "en" && from !== "ko";
}

/** 언어를 따로 알 수 없는 서버 문장(오류)의 `lang`. 한글이 있으면 한국어, 없으면 영어로 본다. */
export function foreignLang(text: string, language: Language): Language | undefined {
  const written: Language = /[가-힣]/.test(text) ? "ko" : "en";
  return written === language ? undefined : written;
}

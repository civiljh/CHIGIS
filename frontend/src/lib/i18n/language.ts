/**
 * 화면의 언어. 처음은 영어이고, 사용자가 고른 언어는 브라우저 저장소에 남긴다(`chooseLanguage`).
 * 화면의 맨 위 컴포넌트에서 `useLanguage()`를 한 번 부르면 언어가 바뀔 때 그 아래가 다시 그려진다.
 * 저장해 둔 언어는 `components/language-sync.tsx`가 화면이 뜬 뒤에 맞춘다
 * (모듈을 읽을 때 맞추면 영어로 미리 그린 화면과 어긋난다).
 */
import { create } from "zustand";

export type Language = "en" | "ko";

export const INITIAL_LANGUAGE: Language = "en";

/** 고른 언어를 두는 브라우저 저장소의 이름 */
export const LANGUAGE_STORAGE_KEY = "chigis.language.v1";

export const useLanguageStore = create<{ language: Language }>()(() => ({ language: INITIAL_LANGUAGE }));

export function useLanguage(): Language {
  return useLanguageStore((state) => state.language);
}

export function currentLanguage(): Language {
  return useLanguageStore.getState().language;
}

/** 지금 언어만 바꾼다. 기억하지는 않는다(저장해 둔 값을 화면에 맞출 때와 시험에서 쓴다). */
export function setLanguage(language: Language): void {
  useLanguageStore.setState({ language });
}

/** 사용자가 고른 언어: 바꾸고 기억한다. 저장소를 쓸 수 없으면 기억하지 않을 뿐 바꾸기는 된다. */
export function chooseLanguage(language: Language): void {
  setLanguage(language);
  try {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
  } catch {
    // 저장소를 막은 브라우저에서는 새로 고치면 처음 언어로 돌아간다.
  }
}

/** 앞서 고른 언어. 없거나 읽지 못하면 null. 브라우저의 언어 설정은 보지 않는다. */
export function readStoredLanguage(): Language | null {
  try {
    const value = window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
    return value === "en" || value === "ko" ? value : null;
  } catch {
    return null;
  }
}

/** 언어가 바뀔 때마다 부른다(같은 언어를 다시 정하면 부르지 않는다). 돌려주는 함수로 그만 듣는다. */
export function onLanguageChange(listener: (language: Language) => void): () => void {
  return useLanguageStore.subscribe((state, previous) => {
    if (state.language !== previous.language) listener(state.language);
  });
}

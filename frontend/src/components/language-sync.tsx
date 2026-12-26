"use client";

import { useLayoutEffect } from "react";
import { LANGUAGE_PENDING_ATTRIBUTE } from "@/lib/i18n/boot";
import { readStoredLanguage, setLanguage, useLanguage } from "@/lib/i18n/language";

/**
 * 저장해 둔 언어를 화면에 맞추고 `<html lang>`을 지금 언어로 둔다. 모든 화면의 뿌리(layout)에서 화면보다 앞에 둔다.
 * layout effect라서 화면이 보이기(paint) 전에, 그리고 지도를 만들고 자료를 받는 effect보다 먼저 맞춘다.
 */
export function LanguageSync() {
  const language = useLanguage();

  useLayoutEffect(() => {
    const stored = readStoredLanguage();
    if (stored) setLanguage(stored);
    document.documentElement.removeAttribute(LANGUAGE_PENDING_ATTRIBUTE);
  }, []);

  useLayoutEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  return null;
}

"use client";

import { useState } from "react";
import { chooseLanguage, useLanguage } from "@/lib/i18n/language";
import { messages } from "@/lib/messages";

/** 접근성 이름은 어느 언어에서나 같고 눈에 보이는 "EN KO"를 품는다(WCAG 2.5.3). 한글이 있으므로 단추에 `lang="ko"`를 붙인다. */
const SWITCH_NAME = "EN KO 한국어 (Korean)";

/** 고른 쪽은 채우고 굵게 한다(색만으로 알리지 않는다). 강제 색 모드에서도 채워 보인다. */
const side = (selected: boolean): string =>
  `flex h-full items-center rounded-full px-1.5 ${
    selected
      ? "bg-accent font-semibold text-surface forced-colors:bg-[Highlight] forced-colors:text-[HighlightText] forced-colors:forced-color-adjust-none"
      : "text-ink-2"
  }`;

/** 화면의 언어를 바꾸는 알약 모양 스위치. 지도 화면의 도구 막대와 다른 화면의 머리글에 둔다. */
export function LanguageSwitch() {
  const korean = useLanguage() === "ko";
  const [used, setUsed] = useState(false);
  const toggle = (): void => {
    chooseLanguage(korean ? "en" : "ko");
    setUsed(true);
  };

  return (
    <>
      <button
        type="button"
        role="switch"
        aria-checked={korean}
        aria-label={SWITCH_NAME}
        lang="ko"
        onClick={toggle}
        className="inline-flex h-8 shrink-0 cursor-pointer items-center rounded-full border border-line bg-surface p-0.5 text-[13px] leading-none print:hidden forced-colors:border-[ButtonText]"
      >
        <span aria-hidden="true" className={side(!korean)}>
          EN
        </span>
        <span aria-hidden="true" className={side(korean)}>
          KO
        </span>
      </button>
      {/* 누른 뒤에만 알린다. 글은 그릴 때 읽으므로 새 언어로 알린다. */}
      <span role="status" className="sr-only">
        {used ? messages.language.announce : ""}
      </span>
    </>
  );
}

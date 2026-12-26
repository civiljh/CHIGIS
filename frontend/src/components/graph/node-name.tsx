"use client";

/**
 * 항목의 이름. 영어 화면에서는 서버가 함께 준 원래 한국어 이름을 아래에 작게 보이고,
 * 옮기지 않아 한국어로 남은 이름은 `lang="ko"`로 표시한다.
 */
import { useLanguage, type Language } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import type { NodeRef } from "@/lib/graph/model";

/** 속성(`title`)에 이름을 넣는 요소에 붙일 `lang`. 영어 화면의 한국어 이름만 표시한다. */
export function koreanLang(text: string, language: Language): "ko" | undefined {
  return language === "en" && /[가-힣]/.test(text) ? "ko" : undefined;
}

export function NodeName({ node, className }: { node: NodeRef; className: string }) {
  const language = useLanguage();
  const original = language === "en" ? node.nameKo : undefined;
  if (original === undefined) return <span className={className}>{mixedText(node.name, language)}</span>;
  return (
    <span className="min-w-0 leading-tight">
      <span className={`block ${className}`}>{mixedText(node.name, language)}</span>{" "}
      <span lang="ko" className={`block text-[13px] font-normal text-ink-2 ${className}`}>
        {original}
      </span>
    </span>
  );
}

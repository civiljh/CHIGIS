/** 서버가 준 글. 화면의 언어와 다르게 남은 글에는 그 글의 `lang`을 붙인다. */
import { foreignLang } from "@/components/zone/server-text";
import { useLanguage } from "@/lib/i18n/language";

export function Server({ children }: { children: string }) {
  const language = useLanguage();
  return <span lang={foreignLang(children, language)}>{children}</span>;
}

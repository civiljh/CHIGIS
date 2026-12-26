import { graphMessages as text } from "@/lib/graph/messages";
import type { NodeKind } from "@/lib/graph/model";
import { useLanguage } from "@/lib/i18n/language";

/** 종류를 고르거나 적는 순서 */
export const KINDS: readonly NodeKind[] = ["heritage", "person", "temple", "text"];

const PATHS: Readonly<Record<NodeKind, string>> = {
  heritage: "M2 2h8v8H2Z",
  person: "M6 1.5a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9Z",
  temple: "M6 1.2 11 10.5H1Z",
  text: "M6 .8 11.2 6 6 11.2 .8 6Z",
};

/** 종류를 색이 아니라 모양으로 가른다: 유산 ■, 인물 ●, 절 ▲, 문헌 ◆. 화면 낭독기에는 종류 이름을 읽어 준다. */
export function KindShape({ kind }: { kind: NodeKind }) {
  const language = useLanguage();
  return (
    <>
      <svg aria-hidden="true" viewBox="0 0 12 12" className="inline-block size-3 shrink-0 fill-current text-ink-2">
        <path d={PATHS[kind]} />
      </svg>
      {/* 빈칸을 span 밖에 둔다. 안에 두면 접근 가능한 이름에서 잘려 이름과 붙는다. */}
      {/* 이름의 언어(`lang="ko"`) 안에 놓여도 종류 이름은 화면의 언어로 읽게 한다. */}
      <span className="sr-only" lang={language === "en" ? "en" : undefined}>
        {text.kinds[kind]}
      </span>{" "}
    </>
  );
}

/** 모양이 뜻하는 종류. 화면 낭독기에는 줄마다 종류 이름을 읽어 주므로 숨긴다. */
export function KindKey({ className = "" }: { className?: string }) {
  return (
    <p aria-hidden="true" className={`m-0 flex flex-wrap gap-x-3 text-[13px] text-ink-2 ${className}`}>
      {KINDS.map((kind) => (
        <span key={kind} className="inline-flex items-center gap-1">
          <KindShape kind={kind} />
          {text.kinds[kind]}
        </span>
      ))}
    </p>
  );
}

import { Fragment } from "react";
import { writeAddress } from "@/lib/graph/address";
import { graphMessages } from "@/lib/graph/messages";
import { nodeOf, type GraphIndex } from "@/lib/graph/model";
import { splitSentence, type Mark, type Segment } from "@/lib/graph/sentences";
import { useLanguage } from "@/lib/i18n/language";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";

const text = graphMessages.evidence;

/** 고른 이름은 진하게 표시만 하고, 다른 이름은 그 이름으로 가는 링크다. */
function Name({ index, segment, selected }: { index: GraphIndex; segment: Segment; selected: string | null }) {
  const id = segment.entity!;
  if (id === selected) return <mark className="rounded-[2px] bg-accent-soft font-semibold text-ink">{segment.text}</mark>;
  const node = nodeOf(index, id)!;
  return (
    <mark className="rounded-[2px] bg-surface-2 text-ink">
      <a
        href={writeAddress(id)}
        title={`${graphMessages.kinds[node.kind]} ${node.name}`}
        className="text-ink underline decoration-ink-2 underline-offset-2 hover:decoration-ink"
      >
        {segment.text}
      </a>
    </mark>
  );
}

interface SentenceTextProps {
  index: GraphIndex;
  sentence: string;
  marks: readonly Mark[];
  selected: string | null;
}

/** 근거 문장 하나. 글은 고치지 않고 이름만 표시한다. */
export function SentenceText({ index, sentence, marks, selected }: SentenceTextProps) {
  const language = useLanguage();
  // 영어 화면에서 원문은 `lang="ko"`로 읽고, 화면의 말(불일치 표시)은 영어로 되돌린다.
  const english = language === "en";
  const segments = splitSentence(sentence, marks, selected);
  return (
    <>
      <p className="m-0 wrap-anywhere" lang={english ? "ko" : undefined}>
        {segments.map((segment, at) =>
          segment.entity === null ? (
            <Fragment key={at}>{segment.text}</Fragment>
          ) : (
            <Fragment key={at}>
              <Name index={index} segment={segment} selected={selected} />
              {segment.mismatch ? (
                <span lang={english ? "en" : undefined} className="mx-1 rounded-[3px] border border-warn-ink/40 bg-warn-soft px-1 text-[13px] text-warn-ink">
                  {text.mismatch}
                </span>
              ) : null}
            </Fragment>
          ),
        )}
      </p>
      {segments.some((segment) => segment.mismatch) ? (
        <p className="m-0 mt-1 text-[13px] text-warn-ink">{text.mismatchNote}</p>
      ) : null}
    </>
  );
}

/** 설명문을 옮긴 묶음마다 붙이는 출처 */
export function Source() {
  const language = useLanguage();
  return (
    <p className="m-0 mt-1 text-[13px] text-ink-2">
      {language === "en" ? <span className="block">{ENGLISH_NOTES.original}</span> : null}
      {text.source}
    </p>
  );
}

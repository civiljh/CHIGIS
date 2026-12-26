/** 근거 문장을 이름이 나온 곳과 나머지 글로 나눈다. 글은 고치지 않는다. */
import type { GraphIndex } from "./model";

/** 문장 안의 이름 하나. 위치는 코드 포인트 단위이며 끝은 제외다. */
export interface Mark {
  entity: string;
  start: number;
  end: number;
  /** 함께 적힌 서기가 연표로 계산한 해와 맞지 않는다 */
  mismatch: boolean;
}

export interface Segment {
  text: string;
  /** 이름이 아닌 글이면 null */
  entity: string | null;
  /** 이 조각에서 끝나는 표시가 "연표와 맞지 않음"이다 */
  mismatch: boolean;
}

/** 그 유산의 문장 하나에 있는 이름 */
export function marksOf(index: GraphIndex, code: string, sentence: number): Mark[] {
  return (index.mentionsOfHeritage.get(code) ?? []).flatMap((mention) =>
    mention.occurrences
      .filter((found) => found.sentence === sentence)
      .map((found) => ({ entity: mention.entity, start: found.start, end: found.end, mismatch: found.ok === false })),
  );
}

/** 그 유산의 설명문에서 이름이 나온 문장 번호(차례대로) */
export function sentencesWith(index: GraphIndex, code: string, entity: string): number[] {
  const mention = index.mentionsOfHeritage.get(code)?.find((item) => item.entity === entity);
  return [...new Set((mention?.occurrences ?? []).map((found) => found.sentence))].sort((a, b) => a - b);
}

/** 겹친 곳에서는 고른 이름이, 아니면 긴 표시가 이긴다. */
function strongest(marks: readonly Mark[], selected: string | null): Mark | null {
  return (
    [...marks].sort(
      (a, b) =>
        Number(b.entity === selected) - Number(a.entity === selected) ||
        b.end - b.start - (a.end - a.start) ||
        a.start - b.start,
    )[0] ?? null
  );
}

export function splitSentence(sentence: string, marks: readonly Mark[], selected: string | null): Segment[] {
  const letters = Array.from(sentence);
  const cuts = [...new Set([0, letters.length, ...marks.flatMap((mark) => [mark.start, mark.end])])].sort(
    (a, b) => a - b,
  );
  const segments: (Segment & { mark: Mark | null })[] = [];
  for (const [at, start] of cuts.slice(0, -1).entries()) {
    const end = cuts[at + 1]!;
    const covering = marks.filter((mark) => mark.start <= start && mark.end >= end);
    const mark = strongest(covering, selected);
    const mismatch = covering.some((item) => item.mismatch && item.end === end);
    const text = letters.slice(start, end).join("");
    const last = segments[segments.length - 1];
    // 같은 표시(또는 글)가 이어지면 한 조각으로 둔다. 다른 표시의 경계가 가운데를 지나도 그렇다.
    if (last && last.mark === mark && !last.mismatch) {
      last.text += text;
      last.mismatch = mismatch;
    } else {
      segments.push({ text, entity: mark?.entity ?? null, mismatch, mark });
    }
  }
  return segments.map(({ text, entity, mismatch }) => ({ text, entity, mismatch }));
}

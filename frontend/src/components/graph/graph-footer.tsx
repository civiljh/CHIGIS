import { Notice } from "@/components/ui";
import { ServerText } from "@/components/zone/server-text";
import { formatDate } from "@/lib/format";
import { graphMessages } from "@/lib/graph/messages";
import type { GraphIndex } from "@/lib/graph/model";
import { Panel } from "./panel";

const text = graphMessages.footer;

/** 읽는 법(서버의 문장 그대로), 만든 날짜, 계산 방법, 분석 ID */
export function GraphFooter({ index, analysisId }: { index: GraphIndex; analysisId: string | null }) {
  const { result } = index;
  const method = result.spatial.verified
    ? text.verified
    : result.spatial.method === "shapely"
      ? text.shapely
      : text.postgisOnly;
  const rows = [
    [text.createdAt, formatDate(result.created_at)],
    [text.method, method],
    [text.analysisId, result.analysis_id],
  ] as const;
  return (
    <Panel heading={text.heading} level={2}>
      {analysisId !== null && analysisId !== result.analysis_id ? (
        <div className="mt-2">
          <Notice tone="warn">{text.otherAnalysis}</Notice>
        </div>
      ) : null}
      <ul className="m-0 mt-2 list-disc space-y-1 pl-5">
        {result.notes.map((note) => (
          <li key={note}>
            <ServerText>{note}</ServerText>
          </li>
        ))}
      </ul>
      <dl className="m-0 mt-3 grid grid-cols-[5rem_minmax(0,1fr)] gap-x-2 text-[13px]">
        {rows.map(([term, value]) => (
          <div key={term} className="contents">
            <dt className="text-ink-2">{term}</dt>
            <dd className="m-0 wrap-anywhere">{value}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}

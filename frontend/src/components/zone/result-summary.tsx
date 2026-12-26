import { useId } from "react";
import { Notice } from "@/components/ui";
import type { ZoneAnalysis } from "@/lib/api";
import { analyzedShare } from "@/lib/zone/analyzed-share";
import { DATA_STATUS_LABELS, zoneMessages } from "@/lib/zone/messages";
import { ServerText } from "./server-text";

const messages = zoneMessages.result;

/** 경고와 요약 의견. 서버가 만든 문장은 고치지 않고 그대로 보인다. */
export function ResultSummary({ analysis }: { analysis: ZoneAnalysis }) {
  const headingId = useId();
  const share = analyzedShare(analysis.zone);
  const { recommendation, warnings } = analysis;
  const status = analysis.analysis.data_status;

  return (
    <>
      {warnings.length > 0 ? (
        <div className="flex flex-col gap-1">
          {warnings.map((warning, index) => (
            <Notice key={`${warning.code}-${index}`} tone="warn">
              <ServerText>{warning.message}</ServerText>
            </Notice>
          ))}
        </div>
      ) : null}
      <section aria-labelledby={headingId} className="mt-2 rounded-[3px] border-2 border-ink-2 px-3 py-2">
        <h3 id={headingId} className="m-0 text-[14px] font-semibold">
          {share.heading ?? messages.recommendationTitle}
        </h3>
        {status !== "real" ? (
          <p className="m-0 mt-1 inline-block rounded-[3px] border border-warn-ink/40 bg-warn-soft px-1.5 text-[13px] text-warn-ink">
            {DATA_STATUS_LABELS[status]}
          </p>
        ) : null}
        {share.sentence ? <p className="m-0 mt-1 font-semibold">{share.sentence}</p> : null}
        <p className="m-0 mt-1">
          <ServerText>{recommendation.text}</ServerText>
        </p>
        {recommendation.notes.map((note) => (
          <p key={note} className="m-0 mt-1">
            <ServerText>{note}</ServerText>
          </p>
        ))}
        <p className="m-0 mt-2 text-[13px] text-ink-2">{messages.notLegal}</p>
      </section>
    </>
  );
}

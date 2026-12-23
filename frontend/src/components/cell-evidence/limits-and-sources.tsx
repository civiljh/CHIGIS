import type { ReactNode } from "react";
import type { CellDetail, SourceInfo } from "@/lib/api";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";
import { findSource } from "@/lib/cell-evidence/sources";
import { formatDate } from "@/lib/format";

const messages = evidenceMessages.sources;

function Block({ heading, children }: { heading: string; children: ReactNode }) {
  return (
    <div>
      <h5 className="m-0 mb-1 text-[14px] font-semibold">{heading}</h5>
      {children}
    </div>
  );
}

function Row({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-2">
      <dt className="text-ink-2">{term}</dt>
      <dd className="m-0 min-w-0 break-words text-right tabular-nums">{children}</dd>
    </div>
  );
}

export interface LimitsAndSourcesProps {
  cell: CellDetail;
  sources: readonly SourceInfo[];
}

/** 결과의 한계, 이 격자에 쓴 자료의 출처(고지 문구 원문), 분석 정보 */
export function LimitsAndSources({ cell, sources }: LimitsAndSourcesProps) {
  return (
    <div className="space-y-3">
      <Block heading={messages.limitations}>
        <ul className="m-0 list-disc space-y-1 pl-5">
          {cell.limitations.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      </Block>

      <Block heading={messages.datasets}>
        <ul className="m-0 list-none space-y-2 p-0">
          {cell.source_ids.map((id) => {
            const source = findSource(sources, id);
            return (
              <li key={id} className="min-w-0 break-words">
                <p className="m-0 font-medium">{source.title}</p>
                {source.attribution.length === 0 ? (
                  <p className="m-0 text-[13px]">{messages.noAttribution}</p>
                ) : (
                  source.attribution.map((text) => (
                    <p key={text} className="m-0 text-[13px]">
                      {text}
                    </p>
                  ))
                )}
                <p className="m-0 text-[13px] text-ink-2">
                  {source.retrieved_at === null ? messages.noRetrieved : messages.retrieved(formatDate(source.retrieved_at))}
                </p>
              </li>
            );
          })}
        </ul>
      </Block>

      <Block heading={messages.analysis}>
        <dl className="m-0">
          <Row term={messages.analysisId}>{cell.analysis.analysis_id}</Row>
          <Row term={messages.analyzedOn}>{formatDate(cell.analysis.created_at)}</Row>
          <Row term={messages.modelVersion}>{cell.analysis.model_version}</Row>
        </dl>
      </Block>
    </div>
  );
}

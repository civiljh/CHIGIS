import { Notice } from "@/components/ui";
import { hasFarWarning } from "@/lib/cell-evidence/sentences";
import { isPreviousAnalysis, runningLine } from "@/lib/report/content";
import { reportMessages as messages } from "@/lib/report/messages";
import { DATA_STATUS_LABELS } from "@/lib/zone/messages";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { AuthorNote } from "./author-note";
import {
  ChecksSection,
  ConditionsSection,
  HeritageSection,
  InfoSection,
  LimitsSection,
  MapSection,
  MetricSections,
  OpinionSection,
  SourcesSection,
  SurroundingsSection,
  TargetSection,
  TypesSection,
  WarningsSection,
  type MetaState,
} from "./report-sections";
import type { MapPictureState } from "./use-map-picture";

export type { MetaState };

/**
 * 인쇄하는 문서. 문서 전체를 표 하나에 담고 머리글을 표 머리(`thead`)에 둔다. 브라우저는 표 머리를
 * 쪽마다 되풀이해 그려, 어느 쪽을 떼어 봐도 참고 자료이며 어떤 자료로 만들었는지 알 수 있다.
 */
export function ReportDocument({
  input,
  createdAt,
  meta,
  picture,
  untranslated = false,
}: {
  input: ZoneReportInput;
  createdAt: string;
  meta: MetaState;
  picture: MapPictureState;
  /** 지금 언어의 분석을 받지 못해 서버 문장이 만들 때의 언어다. */
  untranslated?: boolean;
}) {
  const { analysis } = input;
  const status = analysis.analysis.data_status;
  const previous = meta.status === "ready" && isPreviousAnalysis(analysis, meta.meta);

  return (
    <article className="report rounded-[3px] border border-line bg-surface px-3 py-4 sm:px-10 sm:py-8 print:border-0 print:p-0">
      <table role="presentation" className="w-full table-fixed border-collapse">
        <thead className="hidden break-inside-avoid print:table-header-group">
          <tr>
            <td className="p-0">
              <p className="m-0 mb-3 border-b border-ink-2 pb-1 text-[12px] text-ink-2">{runningLine(status)}</p>
            </td>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className="p-0">
              <header>
                <h1 className="m-0 text-[20px] font-semibold">{messages.documentName}</h1>
                <p className="m-0 mt-1 text-ink-2">{messages.intro}</p>
                {status !== "real" ? (
                  <p className="m-0 mt-2 inline-block rounded-[3px] border border-warn-ink bg-warn-soft px-1.5 text-[13px] text-warn-ink">
                    {DATA_STATUS_LABELS[status]}
                  </p>
                ) : null}
                {previous ? (
                  <div className="mt-2">
                    <Notice tone="warn">{messages.previousAnalysis}</Notice>
                  </div>
                ) : null}
                {untranslated ? (
                  <div className="mt-2">
                    <Notice tone="warn">{messages.screen.relocalizeFailed}</Notice>
                  </div>
                ) : null}
              </header>

              <TargetSection input={input} />
              <MapSection picture={picture} meta={meta.status === "ready" ? meta.meta : null} previous={previous} />
              <WarningsSection warnings={analysis.warnings} />
              <OpinionSection analysis={analysis} />
              <MetricSections inside={analysis.inside} far={hasFarWarning(analysis)} />
              <SurroundingsSection analysis={analysis} />
              <TypesSection types={analysis.inside.types} />
              <HeritageSection analysis={analysis} />
              <ConditionsSection analysis={analysis} />
              <ChecksSection analysis={analysis} />
              <SourcesSection analysis={analysis} meta={meta} previous={previous} />
              <LimitsSection analysis={analysis} meta={meta} previous={previous} />
              <InfoSection analysis={analysis} createdAt={createdAt} />
              <AuthorNote />
            </td>
          </tr>
        </tbody>
      </table>
    </article>
  );
}

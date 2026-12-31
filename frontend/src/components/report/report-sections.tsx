/** 보고서의 묶음들. 값과 문장은 `@/lib/report/content`가 만들고 여기서는 그리기만 한다. */
import { ExternalLink, LevelBadge, LevelBar, LimitedEvidenceTag, Notice } from "@/components/ui";
import { ServerText, useEnglishServerText, useServerLang } from "@/components/zone/server-text";
import type { Meta, ZoneAnalysis } from "@/lib/api";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import {
  analysisRows,
  classRows,
  comparisonView,
  conditionRows,
  heritageView,
  impactView,
  lawCheckedText,
  metricViews,
  opinionView,
  sourceEntries,
  targetRows,
  typeRows,
  validationSentences,
  type HeritageEntry,
} from "@/lib/report/content";
import { reportMessages as messages } from "@/lib/report/messages";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";
import { CHECK_STATUS_LABELS } from "@/lib/zone/messages";
import type { ZoneReportInput } from "@/lib/zone/report-input";
import { ReportMap } from "./report-map";
import { DataTable, Note, ReportSection, Rows, SubHeading } from "./report-parts";
import type { MapPictureState } from "./use-map-picture";

/** 분석 정보(`meta`)는 보고서 화면이 다시 받는다. */
export type MetaState = { status: "loading" } | { status: "ready"; meta: Meta } | { status: "failed" };

export function TargetSection({ input }: { input: ZoneReportInput }) {
  const language = useLanguage();
  // 첫 줄은 사용자가 붙인 구역 이름이라 영어 화면에서 한국어면 `lang="ko"`로 감싼다.
  const rows = targetRows(input).map(([term, value], index) => [term, index === 0 ? mixedText(value, language) : value] as const);
  return (
    <ReportSection heading={messages.target.heading}>
      <Rows rows={rows} />
    </ReportSection>
  );
}

export function MapSection({ picture, meta, previous }: { picture: MapPictureState; meta: Meta | null; previous: boolean }) {
  return (
    <ReportSection heading={messages.map.heading}>
      <ReportMap picture={picture} meta={meta} previous={previous} />
    </ReportSection>
  );
}

export function WarningsSection({ warnings }: { warnings: ZoneAnalysis["warnings"] }) {
  return (
    <ReportSection heading={messages.warnings.heading}>
      {warnings.length === 0 ? (
        <p className="m-0">{messages.warnings.none}</p>
      ) : (
        <div className="flex flex-col gap-1">
          {warnings.map((warning, index) => (
            <div key={`${warning.code}-${index}`} className="report-keep">
              <Notice tone="warn">
                <ServerText>{warning.message}</ServerText>
              </Notice>
            </div>
          ))}
        </div>
      )}
    </ReportSection>
  );
}

export function OpinionSection({ analysis }: { analysis: ZoneAnalysis }) {
  const view = opinionView(analysis);
  return (
    <ReportSection heading={view.heading}>
      <div className="report-keep rounded-[3px] border-2 border-ink-2 px-3 py-2">
        {view.shareSentence ? <p className="m-0 font-semibold">{view.shareSentence}</p> : null}
        <p className="m-0">
          <ServerText>{view.text}</ServerText>
        </p>
        {view.notes.map((note) => (
          <p key={note} className="m-0 mt-1">
            <ServerText>{note}</ServerText>
          </p>
        ))}
        <p className="m-0 mt-2 text-[13px] text-ink-2">{messages.recommendation.note}</p>
      </div>
    </ReportSection>
  );
}

/** 위험도, 신뢰도, 불확실성. 합치지 않고 묶음을 따로 둔다. */
export function MetricSections({ inside, far }: { inside: ZoneAnalysis["inside"]; far: boolean }) {
  const serverLang = useServerLang();
  return metricViews(inside).map((view) => (
    <ReportSection key={view.metric} heading={view.heading}>
      {/* 지표 하나의 안내, 막대, 표, 값은 한 쪽에 함께 둔다(한 쪽보다 훨씬 짧다). */}
      <div className="report-keep">
        <p className="m-0 mb-1 text-[13px] text-ink-2">{view.hint}</p>
        {far && view.metric === "risk" ? (
          <p className="m-0 mb-1">
            <LimitedEvidenceTag />
          </p>
        ) : null}
        <LevelBar metric={view.metric} shares={view.shares} label={view.barLabel} />
        {view.metric === "risk" ? (
          <DataTable
            caption={messages.risk.caption}
            headers={[messages.levels.level, messages.levels.area, messages.levels.percent]}
            rows={classRows(view.shares).map(({ level, label, area, percent }) => [
              label,
              <span key={level} lang={serverLang}>
                <LevelBadge metric="risk" level={level} label={label} />
              </span>,
              area,
              percent,
            ])}
          />
        ) : null}
        <Rows rows={view.rows} />
        {view.environment ? <p className="m-0 mt-1">{view.environment}</p> : null}
      </div>
    </ReportSection>
  ));
}

export function SurroundingsSection({ analysis }: { analysis: ZoneAnalysis }) {
  const view = comparisonView(analysis.inside, analysis.surroundings);
  const words = messages.surroundings;
  return (
    <ReportSection heading={view.heading}>
      {view.data === null ? (
        <p className="m-0">{words.none}</p>
      ) : (
        <>
          <div className="report-lead">
            <Rows rows={[[words.area, view.data.area]]} />
          </div>
          {view.data.bars.map(({ metric, inside, around }) => (
            <div key={metric} className="report-keep mt-2 flex flex-col gap-2">
              <LevelBar metric={metric} shares={inside.shares} label={inside.label} />
              <LevelBar metric={metric} shares={around.shares} label={around.label} />
            </div>
          ))}
          <DataTable
            caption={view.heading}
            headers={[words.item, words.inside, view.around]}
            rows={view.data.rows.map(([label, inside, around]) => [label, label, inside, around])}
          />
        </>
      )}
    </ReportSection>
  );
}

export function TypesSection({ types }: { types: ZoneAnalysis["inside"]["types"] }) {
  const words = messages.types;
  return (
    <ReportSection heading={words.heading}>
      <DataTable
        caption={words.caption}
        headers={[words.column, words.mean, words.highest]}
        rows={typeRows(types).map(([name, mean, highest]) => [name, <ServerText key={name}>{name}</ServerText>, mean, highest])}
      />
    </ReportSection>
  );
}

/** 이름과 종목·구분·유형·시대를 왼쪽에, 거리나 겹친 면적을 오른쪽에 둔다(좁은 화면에서도 넘치지 않는다). */
function HeritageList({ entries }: { entries: readonly HeritageEntry[] }) {
  const language = useLanguage();
  return (
    <ul className="m-0 list-none p-0">
      {entries.map((entry) => (
        <li key={entry.key} className="flex items-baseline justify-between gap-3 border-b border-line py-1">
          <div className="min-w-0">
            <p className="m-0 font-medium">
              <ServerText>{entry.name}</ServerText>
            </p>
            {/* 화면의 말(구역 종류)과 서버의 말이 섞여 있어 한국어만 감싼다. */}
            <p className="m-0 text-[13px] text-ink-2">{mixedText(entry.facts, language)}</p>
          </div>
          <p className="m-0 shrink-0 text-right text-[13px] tabular-nums">{entry.measure}</p>
        </li>
      ))}
    </ul>
  );
}

export function HeritageSection({ analysis }: { analysis: ZoneAnalysis }) {
  const english = useEnglishServerText();
  const view = heritageView(analysis);
  const words = messages.heritage;
  return (
    <ReportSection heading={words.heading}>
      {english ? <Note lead>{ENGLISH_NOTES.names}</Note> : null}
      <SubHeading>{words.overlaps}</SubHeading>
      {view.overlaps.length === 0 ? (
        <p className="m-0">{words.noOverlaps}</p>
      ) : (
        <HeritageList entries={view.overlaps} />
      )}
      <SubHeading>{words.nearby(view.distance)}</SubHeading>
      {view.nearby.length === 0 ? (
        <p className="m-0">{words.noNearby(view.distance)}</p>
      ) : (
        <HeritageList entries={view.nearby} />
      )}
      <SubHeading>{words.nearest}</SubHeading>
      {view.nearest === null ? <p className="m-0">{words.noNearest}</p> : <HeritageList entries={[view.nearest]} />}
      <Note>{words.note}</Note>
    </ReportSection>
  );
}

export function ConditionsSection({ analysis }: { analysis: ZoneAnalysis }) {
  const { impact, surroundings } = analysis;
  const view = impactView(impact);
  const words = messages.conditions;
  return (
    <ReportSection heading={words.heading}>
      <SubHeading>{words.inputHeading}</SubHeading>
      <Rows rows={conditionRows(impact.conditions, surroundings.buffer_m)} />
      <Note>{words.floorsNote}</Note>
      <SubHeading>{words.impactHeading}</SubHeading>
      <Note lead>{words.note}</Note>
      <Rows rows={view.rows} />
      {view.notes.map((note) => (
        <p key={note} className="m-0 mt-1">
          {note}
        </p>
      ))}
    </ReportSection>
  );
}

const STATUS_STYLES = {
  may_apply: "border-warn-ink bg-warn-soft text-warn-ink",
  not_indicated: "border-line text-ink",
  unknown: "border-dashed border-ink-2 text-ink",
} as const;

export function ChecksSection({ analysis }: { analysis: ZoneAnalysis }) {
  const english = useEnglishServerText();
  return (
    <ReportSection heading={messages.checks.heading}>
      {english && analysis.checks.some((check) => check.laws.length > 0) ? <Note lead>{ENGLISH_NOTES.laws}</Note> : null}
      <ul className="m-0 list-none p-0">
        {analysis.checks.map((check) => (
          <li key={check.key} className="border-b border-line py-2">
            <p className="m-0">
              <span className={`mr-1 inline-block rounded-[3px] border px-1.5 text-[13px] ${STATUS_STYLES[check.status]}`}>
                {CHECK_STATUS_LABELS[check.status]}
              </span>{" "}
              <span className="font-medium">
                <ServerText>{check.title}</ServerText>
              </span>
            </p>
            <p className="m-0 mt-1">
              <ServerText>{check.detail}</ServerText>
            </p>
            {check.laws.length > 0 ? (
              <ul className="m-0 mt-1 list-none p-0 text-[13px]">
                {check.laws.map((law) => (
                  <li key={law.url + law.title}>
                    <span className="inline-flex min-h-8 items-center print:min-h-0">
                      <ExternalLink href={law.url}>
                        <ServerText>{law.title}</ServerText>
                      </ExternalLink>
                    </span>
                    {/* 종이에서도 찾아갈 수 있게 주소를 글자로 적는다. */}
                    <span className="block break-all text-ink-2">{law.url}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </li>
        ))}
      </ul>
      <Note>{lawCheckedText(analysis)}</Note>
    </ReportSection>
  );
}

interface FromMeta {
  analysis: ZoneAnalysis;
  meta: MetaState;
  /** 지금 서버의 분석이 이 보고서의 분석과 다름 */
  previous: boolean;
}

export function SourcesSection({ analysis, meta, previous }: FromMeta) {
  const language = useLanguage();
  const words = messages.sources;
  return (
    <ReportSection heading={words.heading}>
      {meta.status === "loading" ? <p className="m-0">{words.loading}</p> : null}
      {meta.status === "failed" ? (
        <>
          <p className="m-0">{words.unavailable}</p>
          <p className="m-0 mt-1 text-[13px] text-ink-2 wrap-anywhere">{words.ids(analysis.source_ids.join(", "))}</p>
        </>
      ) : null}
      {meta.status === "ready" ? (
        <>
          {previous ? <Note lead>{messages.currentAnalysisNote}</Note> : null}
          <ul className="m-0 list-none p-0">
            {sourceEntries(analysis.source_ids, meta.meta.sources).map((source) => (
              <li key={source.id} className="border-b border-line py-1">
                <p className="m-0">{mixedText(source.title, language)}</p>
                {source.attribution.map((line) => (
                  <p key={line} className="m-0 text-[13px] text-ink-2 wrap-anywhere">
                    {mixedText(line, language)}
                  </p>
                ))}
                {source.retrieved ? <p className="m-0 text-[13px] text-ink-2">{source.retrieved}</p> : null}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </ReportSection>
  );
}

function ValidationText({ meta, previous }: Omit<FromMeta, "analysis">) {
  const language = useLanguage();
  const words = messages.limits;
  if (meta.status === "loading") return <p className="m-0">{words.loading}</p>;
  if (meta.status === "failed") return <p className="m-0">{words.unavailable}</p>;
  const { validation } = meta.meta;
  return (
    <>
      {previous ? <Note lead>{messages.currentAnalysisNote}</Note> : null}
      {validation === null ? (
        <p className="m-0">{words.notDone}</p>
      ) : (
        validationSentences(validation).map((sentence) => (
          <p key={sentence} className="m-0 mt-1">
            {mixedText(sentence, language)}
          </p>
        ))
      )}
    </>
  );
}

export function LimitsSection({ analysis, meta, previous }: FromMeta) {
  const words = messages.limits;
  return (
    <ReportSection heading={words.heading}>
      <SubHeading>{words.limitations}</SubHeading>
      <ul className="m-0 list-disc pl-5">
        {analysis.limitations.map((limitation) => (
          <li key={limitation}>
            <ServerText>{limitation}</ServerText>
          </li>
        ))}
      </ul>
      {/* 지수의 결과와 무작위·근접도만 쓴 결과가 쪽 사이에서 갈려 읽히지 않게 함께 둔다. */}
      <div className="report-keep">
        <SubHeading>{words.summary}</SubHeading>
        <ValidationText meta={meta} previous={previous} />
      </div>
    </ReportSection>
  );
}

export function InfoSection({ analysis, createdAt }: { analysis: ZoneAnalysis; createdAt: string }) {
  return (
    <ReportSection heading={messages.info.heading}>
      <div className="report-keep">
        <Rows rows={analysisRows(analysis, createdAt)} />
      </div>
    </ReportSection>
  );
}

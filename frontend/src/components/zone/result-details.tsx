import type { ReactNode } from "react";
import { Button } from "@/components/button";
import { HeritageRelationLink, isFirstOfCode } from "@/components/graph/relation-link";
import { ExternalLink, LevelBar, LimitedEvidenceTag, Section } from "@/components/ui";
import type {
  ClassShare,
  HeritageRef,
  Meta,
  MetricKey,
  TypeSummary,
  ZoneAnalysis,
  ZonePart,
  ZoneSurroundings,
} from "@/lib/api";
import { hasFarWarning } from "@/lib/cell-evidence/sentences";
import { formatArea, formatCount, formatDate, formatDateTime, formatDistance, formatPercent, formatScore } from "@/lib/format";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";
import {
  CHECK_STATUS_LABELS,
  DATA_STATUS_LABELS,
  DEVELOPMENT_TYPE_LABELS,
  ZONE_KIND_LABELS,
  zoneMessages,
} from "@/lib/zone/messages";
import { ServerText, useEnglishServerText } from "./server-text";

const messages = zoneMessages.result;

function Rows({ rows }: { rows: readonly (readonly [term: string, value: ReactNode])[] }) {
  return (
    <dl className="m-0">
      {rows.map(([term, value]) => (
        <div key={term} className="flex justify-between gap-3 border-b border-line py-1">
          <dt className="text-ink-2">{term}</dt>
          <dd className="m-0 min-w-0 text-right tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** 첫 칸이 줄 제목인 표. 숫자 칸은 오른쪽에 맞춘다. */
function DataTable({
  caption,
  headers,
  rows,
  serverTitles = false,
}: {
  caption: string;
  headers: readonly string[];
  rows: readonly (readonly string[])[];
  /** 줄 제목이 서버가 준 말인지(영어 화면에 남은 한국어를 표시한다) */
  serverTitles?: boolean;
}) {
  return (
    <table className="mt-2 w-full border-collapse text-[13px]">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr>
          {headers.map((header, index) => (
            <th
              key={header}
              scope="col"
              className={`border-b border-line py-1 font-medium text-ink-2 ${index === 0 ? "text-left" : "text-right"}`}
            >
              {header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([title, ...cells]) => (
          <tr key={title}>
            <th scope="row" className="border-b border-line py-1 text-left font-normal">
              {serverTitles ? <ServerText>{title!}</ServerText> : title}
            </th>
            {cells.map((cell, index) => (
              <td key={headers[index + 1]} className="border-b border-line py-1 text-right tabular-nums">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SubHeading({ children }: { children: ReactNode }) {
  return <h4 className="mb-1 mt-2 text-[13px] font-semibold">{children}</h4>;
}

const Note = ({ children }: { children: ReactNode }) => <p className="m-0 mt-1 text-[13px] text-ink-2">{children}</p>;

function ZoneSection({ zone }: { zone: ZoneAnalysis["zone"] }) {
  const area = (value: number) => (value > 0 ? formatArea(value) : messages.none);
  return (
    <Section heading={messages.zoneHeading}>
      <Rows
        rows={[
          [messages.areaRow, formatArea(zone.area_m2)],
          [messages.perimeterRow, formatDistance(zone.perimeter_m)],
          [messages.analyzedRow, formatArea(zone.analyzed_area_m2)],
          [messages.waterRow, area(zone.excluded_area_m2)],
          [messages.outsideRow, area(zone.outside_area_m2)],
        ]}
      />
    </Section>
  );
}

function RiskSection({
  inside,
  far,
  onOpenCell,
}: {
  inside: ZonePart;
  /** 알려진 유산이 가까이 없는 구역인가 */
  far: boolean;
  onOpenCell: (cellId: string) => void;
}) {
  const { risk, environment } = inside;
  return (
    <Section heading={messages.riskHeading}>
      {far ? (
        <p className="m-0 mb-1">
          <LimitedEvidenceTag />
        </p>
      ) : null}
      <LevelBar metric="risk" shares={risk.classes} label={messages.riskBar} />
      <DataTable
        serverTitles
        caption={messages.tableCaption}
        headers={[messages.levelColumn, messages.areaColumn, messages.percentColumn]}
        rows={risk.classes.map((share) => [share.label, formatArea(share.area_m2), formatPercent(share.percent)])}
      />
      <Rows
        rows={[
          [messages.mean, formatScore(risk.mean)],
          [messages.highest, formatScore(risk.max)],
        ]}
      />
      <Button onClick={() => onOpenCell(risk.max_cell_id)} className="mt-2">
        {messages.openMaxCell}
      </Button>
      <p className="m-0 mt-2">
        {messages.environment} {messages.mean} {formatScore(environment.mean)} · {messages.highest}{" "}
        {formatScore(environment.max)}
      </p>
    </Section>
  );
}

function ReliabilitySection({
  metric,
  heading,
  hint,
  barLabel,
  shares,
  mean,
  extreme,
}: {
  metric: Exclude<MetricKey, "risk">;
  heading: string;
  hint: string;
  barLabel: string;
  shares: readonly ClassShare[];
  mean: number;
  extreme: readonly [string, number];
}) {
  return (
    <Section heading={heading}>
      <p className="m-0 mb-1 text-[13px] text-ink-2">{hint}</p>
      <LevelBar metric={metric} shares={shares} label={barLabel} />
      <Rows
        rows={[
          [messages.mean, formatScore(mean)],
          [extreme[0], formatScore(extreme[1])],
        ]}
      />
    </Section>
  );
}

function PairedBars({
  metric,
  label,
  inside,
  around,
  where,
}: {
  metric: MetricKey;
  label: (where: string) => string;
  inside: readonly ClassShare[];
  around: readonly ClassShare[];
  where: string;
}) {
  return (
    <div className="mt-2 flex flex-col gap-2">
      <LevelBar metric={metric} shares={inside} label={label(messages.inside)} />
      <LevelBar metric={metric} shares={around} label={label(where)} />
    </div>
  );
}

function SurroundingsSection({ inside, surroundings }: { inside: ZonePart; surroundings: ZoneSurroundings }) {
  const distance = formatDistance(surroundings.buffer_m);
  const where = messages.around(distance);
  const { risk, environment, confidence, uncertainty } = surroundings;
  const heading = messages.surroundingsHeading(distance);

  if (!risk || !environment || !confidence || !uncertainty) {
    return (
      <Section heading={heading}>
        <p className="m-0">{messages.noSurroundingLand}</p>
      </Section>
    );
  }
  const row = (title: string, a: number, b: number) => [title, formatScore(a), formatScore(b)];
  return (
    <Section heading={heading}>
      <Rows rows={[[messages.aroundArea, formatArea(surroundings.area_m2)]]} />
      <PairedBars metric="risk" label={messages.riskPairBar} inside={inside.risk.classes} around={risk.classes} where={where} />
      <PairedBars
        metric="confidence"
        label={messages.confidencePairBar}
        inside={inside.confidence.classes}
        around={confidence.classes}
        where={where}
      />
      <PairedBars
        metric="uncertainty"
        label={messages.uncertaintyPairBar}
        inside={inside.uncertainty.classes}
        around={uncertainty.classes}
        where={where}
      />
      <DataTable
        caption={heading}
        headers={[messages.itemColumn, messages.inside, where]}
        rows={[
          row(messages.riskMean, inside.risk.mean, risk.mean),
          row(messages.riskMax, inside.risk.max, risk.max),
          row(messages.environmentMean, inside.environment.mean, environment.mean),
          row(messages.confidenceMean, inside.confidence.mean, confidence.mean),
          row(messages.confidenceMin, inside.confidence.min, confidence.min),
          row(messages.uncertaintyMean, inside.uncertainty.mean, uncertainty.mean),
          row(messages.uncertaintyMax, inside.uncertainty.max, uncertainty.max),
        ]}
      />
    </Section>
  );
}

function TypesSection({ types }: { types: readonly TypeSummary[] }) {
  return (
    <Section heading={messages.typesHeading}>
      <DataTable
        serverTitles
        caption={messages.typesCaption}
        headers={[messages.typeColumn, messages.mean, messages.highest]}
        rows={types.map((type) => [type.name, formatScore(type.mean), formatScore(type.max)])}
      />
    </Section>
  );
}

function HeritageItem({
  item,
  types,
  measure,
  linked = true,
}: {
  item: HeritageRef;
  types: readonly TypeSummary[];
  measure: string;
  /** 관계 화면으로 가는 링크를 둘지 */
  linked?: boolean;
}) {
  const language = useLanguage();
  const facts = [
    item.designation,
    ZONE_KIND_LABELS[item.zone],
    types.find((type) => type.key === item.type)?.name,
    item.era ?? messages.noEra,
  ];
  return (
    <li className="border-b border-line py-1">
      <p className="m-0 font-medium">
        <ServerText>{item.name}</ServerText>
      </p>
      {/* 화면의 말(구역 종류)과 서버의 말이 섞여 있어 한국어만 감싼다. */}
      <p className="m-0 text-[13px] text-ink-2">{mixedText(facts.filter(Boolean).join(" · "), language)}</p>
      <p className="m-0 text-[13px]">{measure}</p>
      {linked ? <HeritageRelationLink code={item.code} name={item.name} /> : null}
    </li>
  );
}

const itemKey = (item: HeritageRef) => `${item.code}-${item.zone}`;
const distanceText = (meters: number) => (meters === 0 ? messages.touching : formatDistance(meters));

function HeritageSection({ analysis }: { analysis: ZoneAnalysis }) {
  const english = useEnglishServerText();
  const { overlaps, nearby, nearest } = analysis.heritage;
  const { types } = analysis.inside;
  const distance = formatDistance(analysis.surroundings.buffer_m);
  const byDistance = [...nearby].sort((a, b) => a.distance_m - b.distance_m);
  return (
    <Section heading={messages.heritageHeading}>
      {english ? <Note>{ENGLISH_NOTES.names}</Note> : null}
      <SubHeading>{messages.overlapsHeading}</SubHeading>
      {overlaps.length === 0 ? (
        <p className="m-0">{messages.noOverlaps}</p>
      ) : (
        <ul className="m-0 list-none p-0">
          {overlaps.map((item, index) => (
            <HeritageItem
              key={itemKey(item)}
              item={item}
              types={types}
              measure={`${messages.overlapArea} ${formatArea(item.overlap_area_m2)}`}
              linked={isFirstOfCode(overlaps, index)}
            />
          ))}
        </ul>
      )}
      <SubHeading>{messages.nearbyHeading(distance)}</SubHeading>
      {byDistance.length === 0 ? (
        <p className="m-0">{messages.noNearby(distance)}</p>
      ) : (
        <ul className="m-0 list-none p-0">
          {byDistance.map((item, index) => (
            <HeritageItem
              key={itemKey(item)}
              item={item}
              types={types}
              measure={distanceText(item.distance_m)}
              linked={isFirstOfCode(byDistance, index)}
            />
          ))}
        </ul>
      )}
      <SubHeading>{messages.nearestHeading}</SubHeading>
      {nearest === null ? (
        <p className="m-0">{messages.noNearestData}</p>
      ) : (
        <ul className="m-0 list-none p-0">
          <HeritageItem item={nearest} types={types} measure={distanceText(nearest.distance_m)} />
        </ul>
      )}
      <Note>{messages.heritageNote}</Note>
    </Section>
  );
}

function ImpactSection({ impact }: { impact: ZoneAnalysis["impact"] }) {
  const { min, max } = impact.excavation_in_high_risk_m2;
  const hasHigh = impact.high_risk_area_m2 > 0;
  const rows: [string, string][] = [
    [messages.developmentRow, DEVELOPMENT_TYPE_LABELS[impact.conditions.development_type]],
    [messages.excavationRow, formatArea(impact.excavation_area_m2)],
  ];
  if (impact.excavation_volume_m3 !== null) {
    rows.push([messages.volumeRow, messages.volumeValue(formatCount(Math.floor(impact.excavation_volume_m3)))]);
  }
  if (hasHigh) {
    rows.push(
      [messages.highAreaRow, formatArea(impact.high_risk_area_m2)],
      [messages.overlapRangeRow, min === max ? formatArea(max) : `${formatArea(min)}–${formatArea(max)}`],
    );
  }
  return (
    <Section heading={messages.impactHeading}>
      <p className="m-0 mb-1 text-[13px] text-ink-2">{messages.impactNote}</p>
      <Rows rows={rows} />
      {impact.excavation_area_assumed ? <Note>{messages.excavationAssumed}</Note> : null}
      {!hasHigh ? <p className="m-0 mt-1">{messages.noHighArea}</p> : null}
      {hasHigh && impact.avoidable_by_layout !== null ? (
        <p className="m-0 mt-1">{impact.avoidable_by_layout ? messages.avoidable : messages.unavoidable}</p>
      ) : null}
    </Section>
  );
}

const STATUS_STYLES = {
  may_apply: "border-warn-ink/40 bg-warn-soft text-warn-ink",
  not_indicated: "border-line bg-surface text-ink",
  unknown: "border-dashed border-ink-2 bg-surface text-ink",
} as const;

function ChecksSection({ analysis }: { analysis: ZoneAnalysis }) {
  const english = useEnglishServerText();
  return (
    <Section heading={messages.checksHeading}>
      {english && analysis.checks.some((check) => check.laws.length > 0) ? <Note>{ENGLISH_NOTES.laws}</Note> : null}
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
              /* 따로 있는 링크이므로 누르는 높이를 32px 이상으로 한다. */
              <ul className="m-0 mt-1 list-none p-0 text-[13px] [&_a]:inline-flex [&_a]:min-h-8 [&_a]:items-center">
                {check.laws.map((law) => (
                  <li key={law.url + law.title}>
                    <ExternalLink href={law.url}>
                      <ServerText>{law.title}</ServerText>
                    </ExternalLink>
                  </li>
                ))}
              </ul>
            ) : null}
          </li>
        ))}
      </ul>
      <Note>{messages.lawCheckedOn(formatDate(analysis.law_checked_on))}</Note>
    </Section>
  );
}

function LimitsSection({ analysis, meta }: { analysis: ZoneAnalysis; meta: Meta | null }) {
  const language = useLanguage();
  return (
    <Section heading={messages.limitsHeading}>
      <ul className="m-0 list-disc pl-5">
        {analysis.limitations.map((limitation) => (
          <li key={limitation}>
            <ServerText>{limitation}</ServerText>
          </li>
        ))}
      </ul>
      <SubHeading>{messages.sourcesHeading}</SubHeading>
      {meta === null ? (
        <p className="m-0">{messages.sourcesUnavailable}</p>
      ) : (
        <ul className="m-0 list-none p-0">
          {analysis.source_ids.map((id) => {
            const source = meta.sources.find((item) => item.dataset_id === id);
            return (
              <li key={id} className="border-b border-line py-1">
                <p className="m-0">{source ? mixedText(source.title, language) : `${messages.unknownSource} (${id})`}</p>
                {source?.attribution.map((line) => (
                  <p key={line} className="m-0 text-[13px] text-ink-2">
                    {mixedText(line, language)}
                  </p>
                ))}
                {source ? (
                  <p className="m-0 text-[13px] text-ink-2">
                    {source.retrieved_at ? messages.retrievedOn(formatDate(source.retrieved_at)) : messages.retrievedUnknown}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      <div className="mt-2 text-[13px]">
        <Rows
          rows={[
            [messages.dataStatusRow, DATA_STATUS_LABELS[analysis.analysis.data_status]],
            [messages.analysisIdRow, analysis.analysis.analysis_id],
            [messages.analyzedAtRow, formatDateTime(analysis.analyzed_at)],
          ]}
        />
      </div>
    </Section>
  );
}

/** 요약 의견 아래의 상세 결과. 모든 값은 응답에서 온다. */
export function ResultDetails({
  analysis,
  meta,
  onOpenCell,
}: {
  analysis: ZoneAnalysis;
  meta: Meta | null;
  onOpenCell: (cellId: string) => void;
}) {
  const { inside } = analysis;
  return (
    <>
      <ZoneSection zone={analysis.zone} />
      <RiskSection inside={inside} far={hasFarWarning(analysis)} onOpenCell={onOpenCell} />
      <ReliabilitySection
        metric="confidence"
        heading={messages.confidenceHeading}
        hint={messages.confidenceHint}
        barLabel={messages.confidenceBar}
        shares={inside.confidence.classes}
        mean={inside.confidence.mean}
        extreme={[messages.lowestValue, inside.confidence.min]}
      />
      <ReliabilitySection
        metric="uncertainty"
        heading={messages.uncertaintyHeading}
        hint={messages.uncertaintyHint}
        barLabel={messages.uncertaintyBar}
        shares={inside.uncertainty.classes}
        mean={inside.uncertainty.mean}
        extreme={[messages.highestValue, inside.uncertainty.max]}
      />
      <SurroundingsSection inside={inside} surroundings={analysis.surroundings} />
      <TypesSection types={inside.types} />
      <HeritageSection analysis={analysis} />
      <ImpactSection impact={analysis.impact} />
      <ChecksSection analysis={analysis} />
      <LimitsSection analysis={analysis} meta={meta} />
    </>
  );
}

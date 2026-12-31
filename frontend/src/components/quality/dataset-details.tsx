"use client";

import type { ReactNode } from "react";
import { Disclosure, ExternalLink, Notice } from "@/components/ui";
import { ServerText } from "@/components/zone/server-text";
import type { Dataset } from "@/lib/api";
import { hasProblemChecks, known, sortChecks, type DatasetSection } from "@/lib/quality/content";
import { qualityMessages as text } from "@/lib/quality/messages";
import { CheckList, type Folds } from "./check-list";

function Fact({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_minmax(0,1fr)] gap-x-2 border-t border-line py-1 first:border-t-0">
      <dt className="text-ink-2">{term}</dt>
      <dd className="m-0 min-w-0 wrap-anywhere">{children}</dd>
    </div>
  );
}

function Attribution({ lines }: { lines: Dataset["attribution"] }) {
  if (lines === null) return text.unknown;
  if (lines.length === 0) return text.noAttribution;
  return lines.map((line, index) => (
    <p key={index} className="m-0 whitespace-pre-line">
      <ServerText>{line}</ServerText>
    </p>
  ));
}

/** 카탈로그의 값. 없으면 "알려지지 않음" */
const Known = ({ value }: { value: string | null }) => <ServerText>{known(value)}</ServerText>;

/** 이름 바로 아래에 보이는 항목. 표에서는 되풀이하지 않는다. */
interface Above {
  use: boolean;
  reason: string | null;
}

/** 분석에 쓴 자료는 쓰임, 쓰지 않은 자료는 쓰임과 까닭을 이름 아래에 둔다. 나누지 않았으면 모두 표에 둔다. */
function shownAbove(item: Dataset, section: DatasetSection["key"]): Above {
  return { use: section !== "all", reason: section === "unused" ? item.exclusion_reason : null };
}

const Use = ({ item }: { item: Dataset }) => (
  <Fact term={text.details.rows.use}>
    <ServerText>{item.purpose}</ServerText>
  </Fact>
);

const Exclusion = ({ reason }: { reason: string }) => (
  <Fact term={text.details.rows.exclusion}>
    <ServerText>{reason}</ServerText>
  </Fact>
);

/** 카탈로그가 적어 둔 값 */
function Facts({ item, above }: { item: Dataset; above: Above }) {
  const rows = text.details.rows;
  return (
    <dl className="m-0 text-[13px]">
      {above.use ? null : <Use item={item} />}
      {above.reason === null && item.exclusion_reason !== null ? <Exclusion reason={item.exclusion_reason} /> : null}
      <Fact term={rows.extent}>
        <ServerText>{item.spatial_extent}</ServerText>
      </Fact>
      <Fact term={rows.crs}>
        <Known value={item.crs} />
      </Fact>
      <Fact term={rows.processingCrs}>
        {item.processing_crs === null ? text.details.noCoordinates : <Known value={item.processing_crs} />}
      </Fact>
      <Fact term={rows.processing}>
        <ServerText>{item.processing}</ServerText>
      </Fact>
      <Fact term={rows.geometry}>
        <Known value={item.geometry_type} />
      </Fact>
      <Fact term={rows.resolution}>
        <Known value={item.spatial_resolution} />
      </Fact>
      <Fact term={rows.positionError}>
        <Known value={item.position_error} />
      </Fact>
      <Fact term={rows.status}>{text.details.status[item.data_status]}</Fact>
      <Fact term={rows.license}>
        <Known value={item.license} />
      </Fact>
      <Fact term={rows.attribution}>
        <Attribution lines={item.attribution} />
      </Fact>
      <Fact term={rows.notes}>
        <Known value={item.notes} />
      </Fact>
      <Fact term={rows.source}>
        {item.source_url === null ? text.unknown : <ExternalLink href={item.source_url}>{item.source_url}</ExternalLink>}
      </Fact>
    </dl>
  );
}

interface CardProps {
  item: Dataset;
  headingLevel: 3 | 4;
  section: DatasetSection["key"];
  folds: Folds;
}

function DatasetCard({ item, headingLevel, section, folds }: CardProps) {
  const id = `quality-${item.dataset_id}`;
  const Heading = `h${headingLevel}` as const;
  const { quality } = item;
  const above = shownAbove(item, section);

  return (
    <article aria-labelledby={`${id}-name`} className="border-t border-line pt-2 first-of-type:border-t-0">
      <Heading id={`${id}-name`} className="m-0 text-[14px] font-semibold">
        <ServerText>{item.title}</ServerText>
      </Heading>
      {above.use ? (
        <dl className="m-0 mt-1 text-[13px]">
          <Use item={item} />
          {above.reason !== null ? <Exclusion reason={above.reason} /> : null}
        </dl>
      ) : null}
      {item.problem !== null ? (
        <div className="mt-1">
          <Notice tone="warn">
            <p className="m-0">
              <ServerText>{item.problem}</ServerText>
            </p>
          </Notice>
        </div>
      ) : !item.fetched ? (
        <p className="m-0 mt-1 text-ink-2">{text.notFetched}</p>
      ) : null}
      {/* 감싸 두어야 접기 항목이 첫 자식이 되어 윗줄이 겹치지 않는다. */}
      <div>
        <Disclosure
          id={id}
          title={
            <>
              {/* 공백은 span 밖에 둔다. 안에 두면 이름이 붙여 읽히는 도구가 있다. */}
              <span className="sr-only">
                <ServerText>{item.title}</ServerText>
              </span>{" "}
              {text.details.toggle}
            </>
          }
          summary={quality ? text.counts(quality.summary.warn, quality.summary.fail, quality.summary.pass) : undefined}
          open={folds.isOpen(item.dataset_id, hasProblemChecks(item))}
          onToggle={(open) => folds.set(item.dataset_id, open)}
        >
          <Facts item={item} above={above} />
          {quality ? <CheckList datasetId={item.dataset_id} checks={sortChecks(quality.checks)} folds={folds} /> : null}
        </Disclosure>
      </div>
    </article>
  );
}

export function DatasetDetails({ sections, folds }: { sections: readonly DatasetSection[]; folds: Folds }) {
  return sections.map((section) => (
    <div key={section.key} className="mt-3">
      {section.heading !== null ? (
        <h3 className="m-0 border-b border-ink-2 pb-1 text-[14px] font-semibold">{section.heading}</h3>
      ) : null}
      {section.note !== null ? <p className="m-0 mt-1 text-[13px] text-ink-2">{section.note}</p> : null}
      {section.datasets.map((item) => (
        <DatasetCard
          key={item.dataset_id}
          item={item}
          headingLevel={section.heading === null ? 3 : 4}
          section={section.key}
          folds={folds}
        />
      ))}
    </div>
  ));
}

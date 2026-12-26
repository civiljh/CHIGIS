"use client";

import { Fragment } from "react";
import { ServerText } from "@/components/zone/server-text";
import { useMediaQuery } from "@/hooks/use-media-query";
import type { Dataset } from "@/lib/api";
import {
  SUMMARY_COLUMNS,
  hasProblemChecks,
  summaryValues,
  type DatasetSection,
  type SummaryColumn,
} from "@/lib/quality/content";
import { qualityMessages as text } from "@/lib/quality/messages";

/** 이보다 좁으면 표 대신 자료마다 세로로 쌓는다(일곱 열이 읽히는 폭). */
const TABLE_QUERY = "(min-width: 1024px)";

const CAUTION = "rounded-[3px] bg-warn-soft px-1 text-warn-ink";

/** 표에서 한 줄로 두는 열. 날짜나 "실패 0" 같은 말이 두 줄로 끊기면 읽기 어렵다. */
const ONE_LINE: ReadonlySet<SummaryColumn> = new Set(["retrieved", "license", "checks"]);

function DatasetName({ item }: { item: Dataset }) {
  return (
    <>
      <span className="font-medium">
        <ServerText>{item.title}</ServerText>
      </span>
      {item.data_status !== "real" ? (
        <>
          {" "}
          <span className={`inline-block text-[12px] ${CAUTION}`}>{text.details.status[item.data_status]}</span>
        </>
      ) : null}
      {item.problem !== null ? (
        <span className="mt-1 block text-warn-ink">
          <ServerText>{item.problem}</ServerText>
        </span>
      ) : null}
    </>
  );
}

function Value({ item, column, value }: { item: Dataset; column: SummaryColumn; value: string }) {
  const caution =
    (column === "license" && item.license_status === "unconfirmed") || (column === "checks" && hasProblemChecks(item));
  const shown = <ServerText>{value}</ServerText>;
  return caution ? <span className={CAUTION}>{shown}</span> : shown;
}

function SummaryTable({ sections }: { sections: readonly DatasetSection[] }) {
  const head = "border-b border-ink-2 px-2 py-1 text-left align-bottom font-medium text-ink-2";
  const cell = "border-b border-line px-2 py-1.5 align-top tabular-nums";
  return (
    <table className="mt-2 w-full border-collapse text-[13px]">
      <caption className="sr-only">{text.table.caption}</caption>
      <thead>
        <tr>
          <th scope="col" className={head}>
            {text.table.dataset}
          </th>
          {SUMMARY_COLUMNS.map((column) => (
            <th key={column} scope="col" className={head}>
              {text.table.columns[column]}
            </th>
          ))}
        </tr>
      </thead>
      {sections.map((section) => (
        <tbody key={section.key}>
          {section.heading !== null ? (
            <tr>
              <th scope="rowgroup" colSpan={SUMMARY_COLUMNS.length + 1} className="border-b border-ink-2 px-2 pb-1 pt-3 text-left">
                <span className="text-[14px] font-semibold">{section.heading}</span>
                {section.note !== null ? <span className="ml-2 font-normal text-ink-2">{section.note}</span> : null}
              </th>
            </tr>
          ) : null}
          {section.datasets.map((item) => {
            const values = summaryValues(item);
            return (
              <tr key={item.dataset_id}>
                <th scope="row" className={`${cell} w-[22%] text-left font-normal`}>
                  <DatasetName item={item} />
                </th>
                {SUMMARY_COLUMNS.map((column) => (
                  <td key={column} className={ONE_LINE.has(column) ? `${cell} whitespace-nowrap` : cell}>
                    <Value item={item} column={column} value={values[column]} />
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      ))}
    </table>
  );
}

function SummaryList({ sections }: { sections: readonly DatasetSection[] }) {
  return sections.map((section) => (
    <div key={section.key} className="mt-3">
      {section.heading !== null ? (
        <h3 className="m-0 border-b border-ink-2 pb-1 text-[14px] font-semibold">{section.heading}</h3>
      ) : null}
      {section.note !== null ? <p className="m-0 mt-1 text-[13px] text-ink-2">{section.note}</p> : null}
      <ul className="m-0 list-none p-0">
        {section.datasets.map((item) => {
          const values = summaryValues(item);
          return (
            <li key={item.dataset_id} className="border-b border-line py-2 last:border-b-0">
              <p className="m-0">
                <DatasetName item={item} />
              </p>
              <dl className="m-0 mt-1 grid grid-cols-[5rem_minmax(0,1fr)] gap-x-2 text-[13px] tabular-nums">
                {SUMMARY_COLUMNS.map((column) => (
                  <Fragment key={column}>
                    <dt className="text-ink-2">{text.table.columns[column]}</dt>
                    <dd className="m-0 min-w-0 wrap-anywhere">
                      <Value item={item} column={column} value={values[column]} />
                    </dd>
                  </Fragment>
                ))}
              </dl>
            </li>
          );
        })}
      </ul>
    </div>
  ));
}

/**
 * 인쇄할 때는 늘 쌓아 보인다. 종이 폭에서는 화면 폭 조건이 바뀌는데, 브라우저가 쪽을 나눈 뒤에 표가 목록으로
 * 바뀌면 문서가 길어져 마지막 내용이 잘린다.
 */
export function DatasetSummary({ sections, printing }: { sections: readonly DatasetSection[]; printing: boolean }) {
  const wide = useMediaQuery(TABLE_QUERY, true);
  return wide && !printing ? <SummaryTable sections={sections} /> : <SummaryList sections={sections} />;
}

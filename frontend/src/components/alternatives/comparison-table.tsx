"use client";

/**
 * 대안 비교표 그리기. 640px 이상과 인쇄는 표(대안이 열), 좁은 화면은 대안 하나를 골라 값과 기준안과의 차이를
 * 세로로 보인다. 값의 크기로 색이나 순서를 바꾸지 않는다.
 */
import { useId, type CSSProperties, type ReactNode } from "react";
import { SelectField } from "@/components/zone/field";
import { LevelBar } from "@/components/ui";
import { useMediaQuery } from "@/hooks/use-media-query";
import type { AlternativeTable, TableCell, TableGroup, TableLine } from "@/lib/alternatives/content";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";

const TABLE_QUERY = "(min-width: 640px)";

export interface ColumnHead {
  id: string;
  name: string;
  baseline: boolean;
  chosen: boolean;
  /** 이름 아래의 글: 지금 값이 아닌 까닭이나 버전의 기록 */
  notes: readonly string[];
}

interface ComparisonTableProps {
  table: AlternativeTable;
  heads: readonly ColumnHead[];
  onChoose: (id: string) => void;
  /** 열의 단추와 분석 실패. 버전을 볼 때는 없다. */
  actions?: ((id: string) => ReactNode) | undefined;
  printing: boolean;
}

function Line({ line }: { line: TableLine }) {
  const language = useLanguage();
  if (line.lang !== undefined && line.lang !== language) {
    return (
      <p className="m-0" lang={line.lang}>
        {line.text}
      </p>
    );
  }
  return <p className="m-0">{mixedText(line.text, language)}</p>;
}

function CellContent({ cell }: { cell: TableCell }) {
  if (cell.kind === "empty") {
    return (
      <p className="m-0 text-ink-2">
        <span aria-hidden="true">—</span>
        <span className="sr-only">{text.table.noValue}</span>
      </p>
    );
  }
  if (cell.kind === "shares") {
    return (
      // 막대의 이름은 열 머리글과 행 머리글이 이미 말하므로 눈에는 감추고 화면 낭독기에만 남긴다.
      <div className="[&>div>p]:sr-only">
        <LevelBar metric={cell.metric} shares={cell.shares} label={cell.label} />
      </div>
    );
  }
  return (
    <>
      {cell.lines.map((line, index) => (
        <Line key={index} line={line} />
      ))}
      {cell.diff !== null ? <p className="m-0 text-[12px] text-ink-2 print:text-[10px]">{cell.diff}</p> : null}
    </>
  );
}

/** 이름 단추(지도에 보일 대안을 고른다), 기준안 표시, 상태 */
function HeadContent({ head, onChoose, idPrefix }: { head: ColumnHead; onChoose: () => void; idPrefix: string }) {
  const language = useLanguage();
  return (
    <>
      <div className="flex flex-wrap items-center gap-1">
        <button
          type="button"
          data-focus={`column:${head.id}`}
          aria-pressed={head.chosen}
          aria-label={text.alternative.show(head.name)}
          onClick={onChoose}
          className={`max-w-full cursor-pointer rounded-[3px] border px-2 py-0.5 text-left text-[14px] font-semibold wrap-anywhere print:hidden ${
            head.chosen ? "border-accent bg-accent-soft text-accent" : "border-line hover:bg-surface-2"
          }`}
        >
          <span id={`${idPrefix}-name`}>{mixedText(head.name, language)}</span>
        </button>
        {/* 인쇄한 표의 둘째 쪽부터 반복되는 머리글에는 단추의 글이 찍히지 않아(Chrome), 인쇄에서는 이름을 글로
            적는다. 화면의 글에 이름이 두 번 들지 않게 CSS로 그린다. */}
        <span
          aria-hidden="true"
          data-print-name={head.name}
          className="hidden max-w-full text-[12px] font-semibold wrap-anywhere before:content-[attr(data-print-name)] print:inline"
        />
        {head.baseline ? (
          <span id={`${idPrefix}-baseline`} className="rounded-[3px] border border-ink-2 px-1 text-[12px] font-normal print:text-[10px]">
            {text.table.baseline}
          </span>
        ) : null}
      </div>
      {head.notes.length > 0 ? (
        <div id={`${idPrefix}-notes`}>
          {head.notes.map((note) => (
            <p key={note} className="m-0 mt-0.5 text-[12px] font-normal text-ink-2 wrap-anywhere print:text-[10px]">
              {mixedText(note, language)}
            </p>
          ))}
        </div>
      ) : null}
    </>
  );
}

function WideTable({ table, heads, onChoose, actions }: Omit<ComparisonTableProps, "printing">) {
  const language = useLanguage();
  const prefix = useId();
  const style = { "--columns": heads.length } as CSSProperties;
  const stuck = "sticky left-0 bg-surface";
  return (
    // 열이 많으면 표만 가로로 옮긴다. 머리글이 남도록 높이도 이 영역이 가진다. 화면 낭독기 전용 글(absolute)이
    // 먼 열에서 화면 전체를 넓히지 않도록 이 영역을 그 기준(relative)으로 둔다.
    <div
      role="region"
      aria-label={text.table.label}
      tabIndex={0}
      className="relative mt-2 max-h-[75dvh] overflow-auto rounded-[3px] border border-line bg-surface print:max-h-none print:overflow-visible print:border-0"
    >
      <table
        style={style}
        className="w-full min-w-[calc(9rem+var(--columns)*10rem)] table-fixed border-separate border-spacing-0 text-[13px] print:min-w-0 print:text-[10.5px]"
      >
        <caption className="sr-only">{text.table.label}</caption>
        <colgroup>
          <col className="w-36 print:w-24" />
          {heads.map((head) => (
            <col key={head.id} />
          ))}
        </colgroup>
        <thead>
          <tr>
            <th scope="col" className={`${stuck} top-0 z-30 border-b border-ink-2 px-2 print:static`}>
              <span className="sr-only">{text.table.item}</span>
            </th>
            {heads.map((head, index) => {
              const id = `${prefix}-${index}`;
              return (
                <th
                  key={head.id}
                  scope="col"
                  aria-labelledby={head.baseline ? `${id}-name ${id}-baseline` : `${id}-name`}
                  aria-describedby={head.notes.length > 0 ? `${id}-notes` : undefined}
                  className="sticky top-0 z-20 border-b border-ink-2 bg-surface px-2 py-1 text-left align-bottom print:static"
                >
                  <HeadContent head={head} idPrefix={id} onChoose={() => onChoose(head.id)} />
                </th>
              );
            })}
          </tr>
          {actions ? (
            <tr className="print:hidden">
              <td className={`${stuck} z-10 border-b border-line`} />
              {heads.map((head) => (
                <td key={head.id} className="border-b border-line px-2 py-1 align-top">
                  {actions(head.id)}
                </td>
              ))}
            </tr>
          ) : null}
        </thead>
        {table.groups.map((group) => (
          <tbody key={group.key}>
            <tr className="print:break-after-avoid">
              <th scope="rowgroup" colSpan={heads.length + 1} className="border-b border-ink-2 px-2 pb-1 pt-3 text-left">
                {/* 가로로 옮겨도 묶음의 이름과 설명이 보이게 한다. */}
                <span className="sticky left-2 inline-block max-w-[min(100%,36rem)] print:static">
                  <span className="text-[14px] font-semibold print:text-[11px]">{group.heading}</span>
                  {group.hint ? <span className="block font-normal text-ink-2">{group.hint}</span> : null}
                </span>
              </th>
            </tr>
            {group.rows.map((row) => (
              <tr key={row.key} className="print:break-inside-avoid">
                <th
                  scope="row"
                  className={`${stuck} z-10 border-b border-line py-1 pl-2 pr-2 text-left align-top font-normal text-ink-2 print:static`}
                >
                  {mixedText(row.label, language)}
                </th>
                {row.cells.map((cell, index) => (
                  <td key={heads[index]!.id} className="border-b border-line px-2 py-1 align-top tabular-nums wrap-anywhere">
                    <CellContent cell={cell} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  );
}

function StackedGroup({ group, column }: { group: TableGroup; column: number }) {
  const language = useLanguage();
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="mt-4">
      <h2 id={headingId} className="m-0 border-b border-ink-2 pb-1 text-[14px] font-semibold">
        {group.heading}
      </h2>
      {group.hint ? <p className="m-0 mt-1 text-[13px] text-ink-2">{group.hint}</p> : null}
      <dl className="m-0 text-[13px]">
        {group.rows.map((row) => {
          const cell = row.cells[column]!;
          // 수 하나만 이름 옆(오른쪽 끝)에 둔다. 글이나 이름이 값인 줄, 덧붙인 글이 있는 값, 등급 막대는 이름
          // 아래에 왼쪽 맞춤으로 둔다.
          const beside =
            row.figure && (cell.kind === "empty" || (cell.kind === "text" && !cell.sentence && cell.lines.length === 1));
          return (
            <div key={row.key} className={`border-b border-line py-1.5 ${beside ? "flex flex-wrap justify-between gap-x-3" : ""}`}>
              <dt className="min-w-0 text-ink-2">{mixedText(row.label, language)}</dt>
              <dd className={`m-0 min-w-0 tabular-nums wrap-anywhere ${beside ? "text-right" : ""}`}>
                <CellContent cell={cell} />
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

function Stacked({ table, heads, onChoose, actions }: Omit<ComparisonTableProps, "printing">) {
  const pickerId = useId();
  const headId = useId();
  const column = Math.max(0, heads.findIndex((head) => head.chosen));
  const head = heads[column]!;
  return (
    <div className="mt-2">
      <SelectField id={pickerId} label={text.table.pick} value={head.id} onChange={onChoose}>
        {heads.map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
      </SelectField>
      <div className="mt-2 rounded-[3px] border border-line bg-surface p-2">
        <HeadContent head={head} idPrefix={headId} onChoose={() => onChoose(head.id)} />
        {actions ? <div className="mt-1">{actions(head.id)}</div> : null}
      </div>
      {table.groups.map((group) => (
        <StackedGroup key={group.key} group={group} column={column} />
      ))}
    </div>
  );
}

export function ComparisonTable({ printing, ...props }: ComparisonTableProps) {
  const wide = useMediaQuery(TABLE_QUERY, true);
  return wide || printing ? <WideTable {...props} /> : <Stacked {...props} />;
}

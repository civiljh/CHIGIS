/**
 * "한계점"의 비교 묶음(기계학습 모델, 위성 임베딩)이 함께 쓰는 표와 목록.
 * 색이나 화살표로 좋고 나쁨을 나타내지 않고 글자로만 적는다.
 */
import { Fragment, useId, type ReactNode } from "react";
import type { Captured, ModelDifference } from "@/lib/api";
import { evidenceMessages } from "@/lib/cell-evidence/messages";
import { differenceRangeText, differenceText, includesZero } from "@/lib/cell-evidence/model-comparison";
import { intervalText } from "@/lib/cell-evidence/validation";
import { formatPercent } from "@/lib/format";

export const HEADING = "m-0 mb-1 text-[14px] font-semibold";
const COLUMN = "py-1 pr-2 align-bottom text-[13px] font-normal text-ink-2";
const CELL = "py-1 pr-1 align-top";

/** 접는 묶음 안의 작은 제목. 접는 제목보다 한 단계 아래다. */
export type Subheading = "h4" | "h5";

export interface ComparisonTableRow {
  key: string;
  name: ReactNode;
  captured: Captured | null;
  /** 다른 줄이 견주는 기준(지금 방식)인가 */
  baseline: boolean;
  /** 기준 줄이거나 값이 없으면 `null` */
  difference: ModelDifference | null;
  /** 줄 아래에 표 전체 폭으로 적는 설명 */
  note?: ReactNode;
}

function Missing() {
  return (
    <>
      <span aria-hidden="true">–</span>
      <span className="sr-only">{evidenceMessages.validation.noValue}</span>
    </>
  );
}

/** 비율과 90% 범위 */
function CapturedCell({ captured }: { captured: Captured | null }) {
  const site = captured?.site_percent ?? null;
  const interval = captured === null ? null : intervalText(captured);
  return (
    <>
      <span className="block">{site === null ? <Missing /> : formatPercent(site)}</span>
      <span className="block text-[13px] text-ink-2">{interval ?? <Missing />}</span>
    </>
  );
}

/** 지금 방식과의 차이 */
function DifferenceCell({ row }: { row: ComparisonTableRow }) {
  const messages = evidenceMessages.comparison;
  if (row.baseline) return <span className="block">{messages.baseline}</span>;
  const { difference } = row;
  if (difference === null) return <Missing />;
  return (
    <>
      <span className="block">{differenceText(difference.difference)}</span>
      <span className="block text-[13px] text-ink-2">{differenceRangeText(difference)}</span>
      {includesZero(difference) ? <span className="block break-keep text-[13px]">{messages.noDifference}</span> : null}
    </>
  );
}

interface AreaTableProps {
  areaPercent: number;
  rows: readonly ComparisonTableRow[];
  /** 범위의 넓이(%) */
  interval: string;
  /** 첫 칸의 제목 */
  firstColumn: string;
  subheading: Subheading;
}

/** 면적 하나의 표: 방법마다 비율과 범위, 지금 방식과의 차이 */
export function AreaTable({ areaPercent, rows, interval, firstColumn, subheading: Subheading }: AreaTableProps) {
  const headingId = useId();
  const messages = evidenceMessages.comparison;
  const { columns } = messages;
  return (
    <div>
      <Subheading id={headingId} className={HEADING}>
        {messages.tableHeading(`${areaPercent}%`)}
      </Subheading>
      <table aria-labelledby={headingId} className="w-full table-fixed border-collapse text-left tabular-nums">
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className={`${COLUMN} w-25`}>
              {firstColumn}
            </th>
            <th scope="col" className={`${COLUMN} w-22`}>
              {columns.captured(interval)}
            </th>
            <th scope="col" className={`${COLUMN} break-keep`}>
              {columns.difference(interval)}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <Fragment key={row.key}>
              <tr className={row.note ? undefined : "border-b border-line"}>
                <th scope="row" className={`${CELL} break-keep font-medium`}>
                  {row.name}
                </th>
                <td className={CELL}>
                  <CapturedCell captured={row.captured} />
                </td>
                <td className={CELL}>
                  <DifferenceCell row={row} />
                </td>
              </tr>
              {row.note ? (
                <tr className="border-b border-line">
                  <td colSpan={3} className="break-keep pb-1 text-[13px] text-ink-2">
                    {row.note}
                  </td>
                </tr>
              ) : null}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

interface TextListProps {
  heading: string;
  subheading: Subheading;
  items: readonly string[];
  renderItem?: (item: string) => ReactNode;
}

export function TextList({ heading, subheading: Subheading, items, renderItem = (item) => item }: TextListProps) {
  if (items.length === 0) return null;
  return (
    <div>
      <Subheading className={HEADING}>{heading}</Subheading>
      <ul className="m-0 list-disc space-y-1 pl-5">
        {items.map((item) => (
          <li key={item}>{renderItem(item)}</li>
        ))}
      </ul>
    </div>
  );
}

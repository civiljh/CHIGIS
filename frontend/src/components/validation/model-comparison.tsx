import { useId, useState } from "react";
import { Disclosure } from "@/components/ui";
import type { Captured, ModelComparison } from "@/lib/api";
import { bufferText } from "@/lib/cell-evidence/format";
import { evidenceMessages } from "@/lib/cell-evidence/messages";
import {
  COMPARISON_BUFFER_M,
  adoptionRows,
  comparisonTables,
  differenceRangeText,
  differenceText,
  includesZero,
  introSentences,
  type ComparisonRow,
  type ComparisonTable,
} from "@/lib/cell-evidence/model-comparison";
import { intervalText } from "@/lib/cell-evidence/validation";
import { formatCount, formatPercent } from "@/lib/format";

const messages = evidenceMessages.comparison;
const HEADING = "m-0 mb-1 text-[14px] font-semibold";
const COLUMN = "py-1 pr-2 align-bottom text-[13px] font-normal text-ink-2";
const CELL = "py-1 pr-1 align-top";

/** 접는 묶음 안의 작은 제목. 접는 제목보다 한 단계 아래다. */
type Subheading = "h4" | "h5";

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

/** 지금 방식과의 차이. 색이나 화살표로 좋고 나쁨을 나타내지 않고 글자로만 적는다. */
function DifferenceCell({ row }: { row: ComparisonRow }) {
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

function AreaTable({ table, interval, subheading: Subheading }: { table: ComparisonTable; interval: string; subheading: Subheading }) {
  const headingId = useId();
  const { columns } = messages;
  return (
    <div>
      <Subheading id={headingId} className={HEADING}>
        {messages.tableHeading(`${table.areaPercent}%`)}
      </Subheading>
      <table aria-labelledby={headingId} className="w-full table-fixed border-collapse text-left tabular-nums">
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className={`${COLUMN} w-25`}>
              {columns.model}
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
          {table.rows.map((row) => (
            <tr key={row.key} className="border-b border-line">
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
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TextList({ heading, subheading: Subheading, items }: { heading: string; subheading: Subheading; items: readonly string[] }) {
  if (items.length === 0) return null;
  return (
    <div>
      <Subheading className={HEADING}>{heading}</Subheading>
      <ul className="m-0 list-disc space-y-1 pl-5">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

/** 미리 정한 채택 기준과 모델마다의 결과. 충족해도 위험도에는 쓰지 않는다. */
function Adoption({ comparison, subheading: Subheading }: { comparison: ModelComparison; subheading: Subheading }) {
  const { adoption } = messages;
  const rows = adoptionRows(comparison);
  return (
    <div>
      <Subheading className={HEADING}>{adoption.heading}</Subheading>
      <p className="m-0">{comparison.adoption.rule}</p>
      <ul className="m-0 mt-1 list-disc space-y-1 pl-5">
        {rows.map((row) => (
          <li key={row.key}>{adoption.result(row.name, row.met ? adoption.met : adoption.unmet)}</li>
        ))}
      </ul>
      {rows.some((row) => row.met) ? <p className="m-0 mt-1">{adoption.notApplied}</p> : null}
    </div>
  );
}

function Body({ comparison, subheading }: { comparison: ModelComparison; subheading: Subheading }) {
  const tables = comparisonTables(comparison);
  const buffer = bufferText(COMPARISON_BUFFER_M);
  const interval = formatCount(comparison.interval_percent);
  return (
    <div className="space-y-3">
      <div>
        {introSentences(comparison).map((sentence) => (
          <p key={sentence} className="m-0">
            {sentence}
          </p>
        ))}
      </div>
      {/* 여기의 문단에는 m-0을 쓰지 않는다. 쓰면 space-y의 아래 간격이 없어진다. */}
      {tables === null ? (
        <p>{messages.noTables(buffer)}</p>
      ) : (
        <>
          <p className="text-[13px] text-ink-2">{messages.scope(buffer)}</p>
          {tables.map((table) => (
            <AreaTable key={table.areaPercent} table={table} interval={interval} subheading={subheading} />
          ))}
          <p className="text-[13px] text-ink-2">{messages.spread}</p>
        </>
      )}
      <Adoption comparison={comparison} subheading={subheading} />
      <TextList heading={evidenceMessages.validation.findings} items={comparison.findings} subheading={subheading} />
      <TextList heading={evidenceMessages.validation.caveats} items={comparison.caveats} subheading={subheading} />
    </div>
  );
}

interface ModelComparisonSectionProps {
  comparison: ModelComparison | null;
  /** 접는 제목의 단계 */
  level?: 3 | 4;
}

/** "정보" 패널의 "한계점" 항목(접힘): 환경 유사도를 기계학습 모델로 바꿔 확인한 결과. 비교가 없으면 그리지 않는다. */
export function ModelComparisonSection({ comparison, level = 3 }: ModelComparisonSectionProps) {
  const [open, setOpen] = useState(false);
  if (comparison === null) return null;
  return (
    <div className="mt-5">
      <Disclosure
        id="model-comparison"
        title={messages.heading}
        summary={messages.summary}
        headingLevel={level}
        open={open}
        onToggle={setOpen}
      >
        <Body comparison={comparison} subheading={level === 3 ? "h4" : "h5"} />
      </Disclosure>
    </div>
  );
}

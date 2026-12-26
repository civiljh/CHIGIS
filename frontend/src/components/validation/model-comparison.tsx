import { useState } from "react";
import { Disclosure } from "@/components/ui";
import { AreaTable, HEADING, TextList, type Subheading } from "@/components/validation/comparison-table";
import type { ModelComparison } from "@/lib/api";
import { bufferText } from "@/lib/cell-evidence/format";
import { evidenceMessages } from "@/lib/cell-evidence/messages";
import {
  COMPARISON_BUFFER_M,
  adoptionRows,
  comparisonTables,
  introSentences,
} from "@/lib/cell-evidence/model-comparison";
import { formatCount } from "@/lib/format";

const messages = evidenceMessages.comparison;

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
            <AreaTable
              key={table.areaPercent}
              areaPercent={table.areaPercent}
              rows={table.rows}
              interval={interval}
              firstColumn={messages.columns.model}
              subheading={subheading}
            />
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

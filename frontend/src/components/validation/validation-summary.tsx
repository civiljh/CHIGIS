import { Section } from "@/components/ui";
import type { Captured, Validation } from "@/lib/api";
import { bufferText } from "@/lib/cell-evidence/format";
import { evidenceMessages } from "@/lib/cell-evidence/messages";
import {
  DISTANCE_AREA_PERCENT,
  comparisonName,
  distanceRows,
  intervalText,
  methodSentences,
  validationRows,
} from "@/lib/cell-evidence/validation";
import { formatCount, formatPercent } from "@/lib/format";

const messages = evidenceMessages.validation;
const HEADING = "m-0 mb-1 text-[14px] font-semibold";
const TABLE = "w-full table-fixed border-collapse text-left tabular-nums";
const CAPTION = "mb-1 text-left text-[13px] text-ink-2";
const COLUMN = "py-1 pr-3 align-bottom text-[13px] font-normal text-ink-2";
const CELL = "py-1 pr-1 align-top";

/** 항목 안의 작은 제목. 항목 제목보다 한 단계 아래다. */
type Subheading = "h4" | "h5";

function Missing() {
  return (
    <>
      <span aria-hidden="true">–</span>
      <span className="sr-only">{messages.noValue}</span>
    </>
  );
}

/** 비율과 90% 범위. 범위를 빼고 한 숫자만 보이지 않고, 없는 값은 "–"로 적는다. */
function CapturedValue({ captured }: { captured: Captured | null }) {
  const site = captured?.site_percent ?? null;
  const interval = captured === null ? null : intervalText(captured);
  return (
    <>
      <span className="block">{site === null ? <Missing /> : formatPercent(site)}</span>
      <span className="block text-[13px] text-ink-2">{interval ?? <Missing />}</span>
    </>
  );
}

function AreaTable({ validation, subheading: Subheading }: { validation: Validation; subheading: Subheading }) {
  const { columns } = messages;
  return (
    <div>
      <Subheading className={HEADING}>{messages.mainHeading}</Subheading>
      <table className={TABLE}>
        <caption className={CAPTION}>{messages.mainCaption(formatCount(validation.interval_percent))}</caption>
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className={`${COLUMN} w-13`}>
              {columns.area}
            </th>
            <th scope="col" className={COLUMN}>
              {columns.full}
            </th>
            <th scope="col" className={COLUMN}>
              {comparisonName(validation, "proximity_only", columns.proximity)}
            </th>
            <th scope="col" className={COLUMN}>
              {comparisonName(validation, "random", columns.random)}
            </th>
          </tr>
        </thead>
        <tbody>
          {validationRows(validation).map((row) => (
            <tr key={row.areaPercent} className="border-b border-line">
              <th scope="row" className={`${CELL} font-medium`}>
                {row.areaPercent}%
              </th>
              <td className={CELL}>
                <CapturedValue captured={row.full} />
              </td>
              <td className={CELL}>
                <CapturedValue captured={row.proximityOnly} />
              </td>
              <td className={CELL}>
                <CapturedValue captured={row.random} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** 가까이에 알려진 유산이 없는 상황. 전체 지수가 무작위보다 낮아지는 거리를 글자로 표시한다. */
function DistanceTable({ validation, subheading: Subheading }: { validation: Validation; subheading: Subheading }) {
  const { columns } = messages;
  const random = formatPercent(DISTANCE_AREA_PERCENT);
  return (
    <div>
      <Subheading className={HEADING}>{messages.farHeading}</Subheading>
      <table className={TABLE}>
        <caption className={CAPTION}>
          {messages.farCaption(`${DISTANCE_AREA_PERCENT}%`, formatCount(validation.interval_percent))}
        </caption>
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className={`${COLUMN} w-13`}>
              {columns.distance}
            </th>
            <th scope="col" className={COLUMN}>
              {columns.full}
            </th>
            <th scope="col" className={COLUMN}>
              {comparisonName(validation, "environment_only", columns.environment)}
            </th>
          </tr>
        </thead>
        <tbody>
          {distanceRows(validation).map((row) => (
            <tr key={row.bufferM} className="border-b border-line">
              <th scope="row" className={`${CELL} font-medium`}>
                {bufferText(row.bufferM)}
              </th>
              <td className={CELL}>
                <CapturedValue captured={row.full} />
                {row.belowRandom ? <span className="block text-[13px] font-semibold">{messages.belowRandom}</span> : null}
              </td>
              <td className={CELL}>
                <CapturedValue captured={row.environmentOnly} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="m-0 mt-1 text-[13px] text-ink-2">
        {messages.random(random)} {messages.farExplain}
      </p>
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

/** "정보" 패널의 "한계점" 항목: 이 분석이 얼마나 맞는지 확인한 방법과 결과. `level`은 이 항목의 제목 단계 */
export function ValidationSummary({ validation, level = 3 }: { validation: Validation | null; level?: 3 | 4 }) {
  const subheading: Subheading = level === 3 ? "h4" : "h5";
  return (
    <Section heading={messages.heading} level={level}>
      {validation === null ? (
        <p className="m-0">{messages.notDone}</p>
      ) : (
        <div className="space-y-3">
          <div>
            {methodSentences(validation).map((sentence) => (
              <p key={sentence} className="m-0">
                {sentence}
              </p>
            ))}
          </div>
          <AreaTable validation={validation} subheading={subheading} />
          <DistanceTable validation={validation} subheading={subheading} />
          <TextList heading={messages.findings} items={validation.findings} subheading={subheading} />
          <TextList heading={messages.caveats} items={validation.caveats} subheading={subheading} />
        </div>
      )}
    </Section>
  );
}

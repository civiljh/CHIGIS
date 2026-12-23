import type { DeductionBreakdown } from "@/lib/cell-evidence/deductions";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";
import { formatScore } from "@/lib/format";

const messages = evidenceMessages.confidence;
const NUMBER = "py-1 pl-3 text-right align-top tabular-nums whitespace-nowrap";
const TEXT = "py-1 text-left align-top font-normal";

export interface ConfidenceBreakdownProps {
  score: number;
  breakdown: DeductionBreakdown;
}

/** 100점에서 감점을 빼 지금 점수가 되는 과정. 감점의 합이 점수와 어긋나면 과정을 보이지 않는다. */
export function ConfidenceBreakdown({ score, breakdown }: ConfidenceBreakdownProps) {
  const { consistent, groups, unused } = breakdown;
  const columns = consistent ? 3 : 2;

  return (
    <div className="space-y-2">
      <p className="m-0">{consistent ? messages.intro : messages.mismatch}</p>
      <table className="w-full border-collapse text-[13px]">
        <caption className="sr-only">{messages.caption}</caption>
        <thead className="text-ink-2">
          <tr className="border-b border-line">
            <th scope="col" className={TEXT}>
              {messages.reason}
            </th>
            <th scope="col" className={`${NUMBER} font-normal`}>
              {messages.points}
            </th>
            {consistent ? (
              <th scope="col" className={`${NUMBER} font-normal`}>
                {messages.remaining}
              </th>
            ) : null}
          </tr>
        </thead>
        {consistent ? (
          <tbody>
            <tr>
              <th scope="row" className={TEXT}>
                {messages.start}
              </th>
              <td className={NUMBER} />
              <td className={NUMBER}>{formatScore(100)}</td>
            </tr>
          </tbody>
        ) : null}
        {groups.map((group) => (
          <tbody key={group.scope} className="border-t border-line">
            <tr>
              <th scope="rowgroup" colSpan={columns} className="pt-1 text-left font-semibold">
                {group.scope === "city" ? messages.city : messages.cell}
              </th>
            </tr>
            {group.steps.map((step) => (
              <tr key={step.key}>
                <th scope="row" className={TEXT}>
                  {step.label}
                </th>
                <td className={NUMBER}>−{formatScore(step.points)}</td>
                {step.remaining !== null ? <td className={NUMBER}>{formatScore(step.remaining)}</td> : null}
              </tr>
            ))}
          </tbody>
        ))}
        {consistent ? (
          <tfoot className="border-t-2 border-line font-semibold">
            <tr>
              <th scope="row" className="py-1 text-left">
                {messages.total}
              </th>
              <td className={NUMBER} />
              <td className={NUMBER}>{formatScore(score)}</td>
            </tr>
          </tfoot>
        ) : null}
      </table>
      {unused.length > 0 ? (
        <div className="text-[13px] text-ink-2">
          <p id="evidence-unused" className="m-0">
            {messages.none}
          </p>
          <ul aria-labelledby="evidence-unused" className="m-0 list-none p-0 pl-2">
            {unused.map((item) => (
              <li key={item.key}>{item.label}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <p className="m-0 text-[13px] text-ink-2">{messages.rule}</p>
      <p className="m-0 text-[13px] text-ink-2">{messages.correlation}</p>
    </div>
  );
}

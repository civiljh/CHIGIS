/** "판정": 서버의 문장과, 따로 고른 확인 지점에서 잰 오차의 표. 문장과 표는 접지 않고 늘 함께 보인다. */
import { useId, type ReactNode } from "react";
import { PANEL } from "@/components/graph/panel";
import { foreignLang } from "@/components/zone/server-text";
import type { GeorefCompared, GeorefVerification } from "@/lib/api/georef";
import { formatCount } from "@/lib/format";
import { meters } from "@/lib/georef/format";
import { georefMessages as text } from "@/lib/georef/messages";
import type { Language } from "@/lib/i18n/language";

const CELL = "border-t border-line py-1 pr-2 text-right tabular-nums";

function Compared({ name, set }: { name: string; set: GeorefCompared }) {
  const rows: readonly (readonly [string, "median_m" | "p90_m" | "mean_m"])[] = [
    [text.verdict.median, "median_m"],
    [text.verdict.p90, "p90_m"],
    [text.verdict.mean, "mean_m"],
  ];
  return (
    <tbody>
      <tr>
        <th scope="colgroup" colSpan={3} className="border-t border-line pt-2 pb-1 text-left font-semibold">
          {name}
        </th>
      </tr>
      {rows.map(([label, key]) => (
        <tr key={key}>
          <th scope="row" className="border-t border-line py-1 pr-2 text-left font-normal">
            {label}
          </th>
          <td className={CELL}>{meters(set.now[key])}</td>
          <td className={CELL}>{meters(set.trial[key])}</td>
        </tr>
      ))}
    </tbody>
  );
}

interface VerdictSectionProps {
  verification: GeorefVerification;
  language: Language;
}

export function VerdictSection({ verification, language }: VerdictSectionProps) {
  const headingId = useId();
  const sentence = (value: string): ReactNode => (
    <p className="m-0 mt-2" lang={foreignLang(value, language)}>
      {value}
    </p>
  );
  const { clear, all, statement, note } = verification;

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.verdict.heading}
      </h2>
      {sentence(statement)}
      {note === null ? null : sentence(note)}
      <table className="mt-2 w-full border-collapse text-[13px]">
        <caption className="pb-1 text-left font-medium">{text.verdict.tableCaption}</caption>
        <thead>
          <tr>
            <th scope="col" className="py-1 pr-2 text-left font-normal text-ink-2">
              {text.verdict.item}
            </th>
            <th scope="col" className="py-1 pr-2 text-right font-normal text-ink-2">
              {text.verdict.now}
            </th>
            <th scope="col" className="py-1 pr-2 text-right font-normal text-ink-2">
              {text.verdict.trial}
            </th>
          </tr>
        </thead>
        <Compared name={text.verdict.clearSet(formatCount(clear.points))} set={clear} />
        <Compared name={text.verdict.allSet(formatCount(all.points))} set={all} />
      </table>
    </section>
  );
}

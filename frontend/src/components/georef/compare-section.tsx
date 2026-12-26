"use client";

/** "변환 비교": 결과 파일의 일곱 변환을 전체와 도엽마다 본다. 어긋남이며 정확도가 아니다. */
import { useId, useState } from "react";
import { PANEL } from "@/components/graph/panel";
import type { GeorefResult } from "@/lib/api/georef";
import { formatCount } from "@/lib/format";
import { georefMessages as text } from "@/lib/georef/messages";
import type { Language } from "@/lib/i18n/language";
import { TransformTable, type TransformRow } from "./transform-table";

/** 고른 도엽이 없으면 전체 */
const ALL = "";

interface CompareSectionProps {
  result: GeorefResult;
  language: Language;
}

export function CompareSection({ result, language }: CompareSectionProps) {
  const headingId = useId();
  const selectId = useId();
  const [sheet, setSheet] = useState(ALL);
  const statsOf = (transform: GeorefResult["transforms"][number]) =>
    sheet === ALL ? transform.overall : (transform.sheets[sheet] ?? null);
  const rows: readonly TransformRow[] = result.transforms.map((transform) => ({
    id: transform.id,
    name: transform.name,
    stats: statsOf(transform),
    note: text.transforms.notMeasured,
    marks: transform.id === result.trial.transform ? [text.transforms.trial] : [],
  }));
  const points = result.transforms.map((transform) => statsOf(transform)?.points).find((value) => value !== undefined);

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.transforms.heading}
      </h2>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <label htmlFor={selectId} className="text-[13px] text-ink-2">
          {text.transforms.sheet}
        </label>
        <select
          id={selectId}
          value={sheet}
          onChange={(event) => setSheet(event.target.value)}
          className="h-8 min-w-0 rounded-[3px] border border-line bg-surface px-2"
        >
          <option value={ALL}>{text.transforms.allSheets}</option>
          {result.sheets.map((item) => (
            <option key={item.id} value={item.id} lang="ko">
              {text.map.sheetName(item.name_ko, item.name)}
            </option>
          ))}
        </select>
        {points !== undefined ? <span className="text-[13px] text-ink-2">{text.transforms.points(formatCount(points))}</span> : null}
      </div>
      <TransformTable caption={text.transforms.caption} rows={rows} language={language} />
      <p className="m-0 mt-2 text-[13px] text-ink-2">{text.transforms.note}</p>
    </section>
  );
}

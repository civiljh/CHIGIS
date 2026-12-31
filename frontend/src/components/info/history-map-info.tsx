import { ExternalLink } from "@/components/ui";
import type { HistoryMap } from "@/lib/api";
import { formatDate, formatDistance, formatPercent } from "@/lib/format";
import { historyMessages as text } from "@/lib/histmap/messages";
import { SHEET_ISSUED_ON } from "@/lib/histmap/sheet-imprints";

/** 도엽의 측도·수정 연도와, 아는 도엽이면 발행일 */
function sheetDates({ id, surveyed, revised }: HistoryMap["sheets"][number]): string {
  const issuedOn = SHEET_ISSUED_ON[id];
  return text.sheetYears(surveyed, revised, issuedOn === undefined ? undefined : formatDate(issuedOn));
}

/** 과거 지도(옛 지형도)의 설명. 이름, 성격, 도엽, 위치 차이, 주의할 점, 출처, 이용 조건, 받은 날 */
export function HistoryMapInfo({ map }: { map: HistoryMap }) {
  const { median_m, max_m } = map.position_check;

  return (
    <div className="flex flex-col gap-2">
      <p className="m-0">{map.title}</p>
      {text.about.map((paragraph) => (
        <p key={paragraph} className="m-0">
          {paragraph}
        </p>
      ))}
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {map.sheets.map((sheet) => (
          <li key={sheet.id}>
            {/* 도엽 이름은 어느 언어에서나 원래 이름(한국어, 한자)이다. */}
            <span lang="ko" className="font-medium">
              {text.sheet(sheet.name_ko, sheet.name)}
            </span>
            <span className="text-ink-2"> · {sheetDates(sheet)} · </span>
            <ExternalLink href={sheet.source_url}>
              {/* 공백은 span 밖에 둔다. 안에 두면 이름이 붙여 읽히는 도구가 있다. */}
              <span lang="ko" className="sr-only">
                {sheet.name_ko}
              </span>{" "}
              {text.original}
            </ExternalLink>
          </li>
        ))}
      </ul>
      <p className="m-0">
        {text.coverage(formatDistance(median_m), formatDistance(max_m), formatPercent(map.land_covered_percent))}
      </p>
      <ul className="m-0 flex list-disc flex-col gap-1 pl-5">
        {map.notes.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
      <dl className="m-0 text-[13px] text-ink-2">
        <div>
          <dt className="inline">{text.source}: </dt>
          <dd className="m-0 inline break-words">{map.attribution.join(", ")}</dd>
        </div>
        <div>
          <dt className="inline">{text.license}: </dt>
          <dd className="m-0 inline break-words">{map.license}</dd>
        </div>
        <div>
          <dt className="inline">{text.retrieved}: </dt>
          <dd className="m-0 inline">{formatDate(map.retrieved_at)}</dd>
        </div>
      </dl>
    </div>
  );
}

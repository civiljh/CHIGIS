"use client";

/** "누른 자리": 지도에서 누른 가장 위의 것(확인 지점, 기준점, 칸)의 값을 지금 방식과 시험판 둘 다 적는다. */
import { useEffect, useId, useRef } from "react";
import { PANEL } from "@/components/graph/panel";
import type { GeorefResult, GeorefSheet } from "@/lib/api/georef";
import { meters, trimmedMeters } from "@/lib/georef/format";
import { distanceBetween, lengthOf } from "@/lib/georef/geo";
import { georefMessages as text } from "@/lib/georef/messages";
import type { View } from "@/lib/georef/map-data";
import type { Hit } from "@/lib/georef/overlay";
import { useLanguage } from "@/lib/i18n/language";

/** `hit`이 null이면 누른 곳에 아무것도 없었다. */
export interface Spot {
  hit: Hit | null;
}

interface SpotSectionProps {
  result: GeorefResult;
  /** 아직 누르지 않았으면 null */
  spot: Spot | null;
  view: View;
}

/** 도엽 이름은 한국어 자료다. 영어 화면에서는 언어를 알린다. */
function SheetName({ sheet }: { sheet: GeorefSheet }) {
  const language = useLanguage();
  return <span lang={language === "ko" ? undefined : "ko"}>{text.map.sheetName(sheet.name_ko, sheet.name)}</span>;
}

/** 지금 방식과 시험판을 나란히 적는다. 지도에서 보고 있는 쪽에 표시를 붙인다. */
function Both({ caption, now, trial, view }: { caption: string; now: string; trial: string; view: View }) {
  const columns = [
    ["now", text.spot.now, now],
    ["trial", text.spot.trial, trial],
  ] as const;
  return (
    <table className="mt-1 w-full table-fixed border-collapse text-[13px]">
      <caption className="pb-0.5 text-left text-ink-2">{caption}</caption>
      <thead>
        <tr>
          {columns.map(([key, label]) => (
            <th key={key} scope="col" className="py-1 pr-2 text-left align-bottom font-medium">
              {label}
              {view === key ? <span className="ml-1 font-normal text-ink-2">{text.spot.viewing}</span> : null}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        <tr>
          {columns.map(([key, , value]) => (
            <td key={key} className="border-t border-line py-1 pr-2 text-[15px] tabular-nums">
              {value}
            </td>
          ))}
        </tr>
      </tbody>
    </table>
  );
}

function Value({ result, hit, view }: { result: GeorefResult; hit: Hit; view: View }) {
  const sheetOf = (id: string): GeorefSheet | undefined => result.sheets.find((sheet) => sheet.id === id);

  if (hit.kind === "summit") {
    const summit = result.summits[hit.index];
    if (!summit) return null;
    const sheet = sheetOf(summit.sheet);
    return (
      <>
        <p className="m-0 font-medium">
          {summit.clear ? text.spot.summitClear : text.spot.summitOther}
          {sheet ? (
            <>
              {" · "}
              <SheetName sheet={sheet} />
            </>
          ) : null}
        </p>
        <p className="m-0 text-[13px] text-ink-2">
          {text.spot.height}: {trimmedMeters(summit.printed_m)}
        </p>
        <Both caption={text.spot.error} now={meters(summit.now_m)} trial={meters(summit.trial_m)} view={view} />
      </>
    );
  }

  if (hit.kind === "point") {
    const at = result.points.findIndex((point) => point.id === hit.key);
    const point = result.points[at];
    if (!point) return null;
    const sheet = sheetOf(point.sheet);
    // 고치는 화면의 번호와 같게: 도엽 안에서 몇 번째인지
    const number = result.points.slice(0, at + 1).filter((item) => item.sheet === point.sheet).length;
    return (
      <>
        <p className="m-0 font-medium">
          {text.spot.point(number)}
          {sheet ? (
            <>
              {" · "}
              <SheetName sheet={sheet} />
            </>
          ) : null}
        </p>
        <Both
          caption={text.spot.offset}
          now={meters(distanceBetween(point.target, point.old))}
          trial={point.residual ? meters(lengthOf(point.residual)) : text.spot.notMeasured}
          view={view}
        />
      </>
    );
  }

  const cell = result.error_map.cells[hit.index];
  if (!cell) return null;
  const value = (found: number | null): string => (found === null ? text.spot.unknown : meters(found));
  return (
    <>
      <p className="m-0 font-medium">{text.spot.cell}</p>
      <Both caption={text.spot.offset} now={value(cell.now_m)} trial={value(cell.trial_m)} view={view} />
    </>
  );
}

export function SpotSection({ result, spot, view }: SpotSectionProps) {
  const headingId = useId();
  const sectionRef = useRef<HTMLElement>(null);

  // 지도를 누르면 패널 안에서 이 자리가 보이게 옮긴다. 좁은 화면(패널이 따로 스크롤하지 않음)에서는 두어 둔다.
  useEffect(() => {
    const section = sectionRef.current;
    const panel = section?.closest<HTMLElement>("[data-georef-panel]");
    if (!spot || !section || !panel || window.getComputedStyle(panel).overflowY !== "auto") return;
    const { top, bottom } = section.getBoundingClientRect();
    const box = panel.getBoundingClientRect();
    if (bottom > box.bottom) panel.scrollTop += Math.min(bottom - box.bottom, top - box.top);
    else if (top < box.top) panel.scrollTop -= box.top - top;
  }, [spot]);

  return (
    <section ref={sectionRef} aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.spot.heading}
      </h2>
      <div role="status" className="mt-1">
        {spot === null ? (
          <p className="m-0 text-[13px] text-ink-2">{text.spot.hint}</p>
        ) : spot.hit === null ? (
          <p className="m-0 text-[13px] text-ink-2">{text.spot.nothing}</p>
        ) : (
          <Value result={result} hit={spot.hit} view={view} />
        )}
      </div>
    </section>
  );
}

/** 지금 보는 지도의 범례. 색마다 이름을 적는다. 칸 수는 지도에 보인 수이며 시 전체의 비율이 아니다. */
import type { OldmapResult } from "@/lib/api/oldmap";
import { CHANGE_COLORS, CLASS_COLORS, COVER_COLORS } from "@/lib/oldmap/colors";
import { count } from "@/lib/oldmap/format";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import type { Mode } from "@/lib/oldmap/overlay";
import { Server } from "./server-text";
import { Swatch, SymbolIcon } from "./swatch";

const LIST = "m-0 mt-1 flex list-none flex-col gap-1 p-0 text-[13px]";
const NOTE = "m-0 mt-1 text-[13px] text-ink-2";

/** 색 칸, 이름, 오른쪽의 칸 수 */
function Row({ color, name, cells }: { color: string; name: string; cells?: number }) {
  return (
    <div className="flex min-h-5 items-center gap-2">
      <Swatch color={color} />
      <span className="min-w-0 flex-1">
        <Server>{name}</Server>
      </span>
      {cells === undefined ? null : <span className="shrink-0 tabular-nums text-ink-2">{text.legend.cells(count(cells))}</span>}
    </div>
  );
}

function OldLegend({ result }: { result: OldmapResult }) {
  return (
    <>
      <ul className={LIST}>
        {result.classes.map((item) => (
          <li key={item.id}>
            <Row color={CLASS_COLORS[item.id]} name={item.name} cells={item.cells} />
            <p className="m-0 pl-[1.375rem] text-ink-2">
              <span className="sr-only">{text.legend.original}: </span>
              <Server>{item.legend}</Server>
            </p>
            {item.few_tests ? <p className="m-0 pl-[1.375rem] text-warn-ink">{text.legend.fewTests}</p> : null}
          </li>
        ))}
        <li className="flex min-h-5 items-center gap-2">
          <Swatch color="#c3ccd0" hatched />
          <span>{text.legend.hatch}</span>
        </li>
      </ul>
      <p className={NOTE}>{text.legend.countsNote}</p>
    </>
  );
}

function NowLegend({ result }: { result: OldmapResult }) {
  return (
    <>
      <ul className={LIST}>
        {result.covers.map((item) => (
          <li key={item.id}>
            <Row color={COVER_COLORS[item.id]} name={item.name} />
          </li>
        ))}
      </ul>
      <p className={NOTE}>{text.legend.nowNote}</p>
    </>
  );
}

function ChangeLegend({ result }: { result: OldmapResult }) {
  return (
    <>
      <ul className={LIST}>
        {result.changes.map((item) => (
          <li key={item.id}>
            <Row color={CHANGE_COLORS[item.id]} name={item.name} cells={item.cells} />
          </li>
        ))}
      </ul>
      <p className="m-0 mt-1 text-[13px]">{text.legend.changeNote}</p>
      <p className={NOTE}>{text.legend.countsNote}</p>
    </>
  );
}

function SymbolLegend({ result }: { result: OldmapResult }) {
  return (
    <div className="mt-2">
      <p className="m-0 text-[13px] font-medium">{text.legend.symbols}</p>
      <ul className={LIST}>
        {result.symbols
          .filter((item) => item.shown)
          .map((item) => (
            <li key={item.id} className="flex min-h-5 items-center gap-2">
              <SymbolIcon id={item.id} />
              <span className="min-w-0 flex-1">
                <Server>{item.name}</Server>
              </span>
              <span className="shrink-0 tabular-nums text-ink-2">{text.legend.found(count(item.count))}</span>
            </li>
          ))}
      </ul>
    </div>
  );
}

export function Legend({ result, mode, symbols }: { result: OldmapResult; mode: Mode; symbols: boolean }) {
  return (
    <section aria-label={text.legend.heading} className="mt-2 border-t border-line pt-2">
      {mode === "old" ? <OldLegend result={result} /> : mode === "now" ? <NowLegend result={result} /> : <ChangeLegend result={result} />}
      {symbols ? <SymbolLegend result={result} /> : null}
    </section>
  );
}

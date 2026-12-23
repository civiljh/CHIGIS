import { Meter } from "./meter";
import type { Factor } from "@/lib/api";
import { factorValueText, looksOutsideRange } from "@/lib/cell-evidence/format";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";
import { factorShares, rangeText } from "@/lib/cell-evidence/sentences";

const messages = evidenceMessages.environment;

/** 두 비율을 같은 눈금(0–100%)의 막대 둘로 견준다. 숫자는 위 문장이 전하므로 장식이다. */
function ShareBars({ site, area }: { site: number; area: number }) {
  return (
    <div
      aria-hidden="true"
      className="my-1 grid grid-cols-[3.5rem_minmax(0,1fr)] items-center gap-x-2 gap-y-1 text-[13px] text-ink-2"
    >
      <span>{messages.siteBar}</span>
      <Meter value={site} fill="bg-ink" marker={{ "data-share-bar": "site" }} />
      <span>{messages.areaBar}</span>
      <Meter value={area} fill="bg-ink-2/50" marker={{ "data-share-bar": "area" }} />
    </div>
  );
}

/** 환경 유사도의 요인 하나: 이 격자의 값과 구간, 두 비율 */
export function FactorItem({ factor }: { factor: Factor }) {
  const shares = factorShares(factor);
  const range = rangeText(factor.range_min, factor.range_max, factor.unit);

  return (
    <li className="border-t border-line pt-2 first:border-t-0 first:pt-0">
      <p className="m-0 flex items-baseline justify-between gap-2">
        <span className="min-w-0 font-medium">{factor.name}</span>{" "}
        <span className="tabular-nums">{factorValueText(factor.value, factor.unit, factor.range_max)}</span>
      </p>
      {shares === null ? (
        <>
          {range !== null ? <p className="m-0">{messages.rangeOnly(range)}</p> : null}
          <p className="m-0 text-[13px] text-ink-2">{messages.noData}</p>
        </>
      ) : (
        <>
          <p className="m-0">{shares.sentence}</p>
          <ShareBars site={shares.sitePercent} area={shares.areaPercent} />
          <p className="m-0 text-[13px] font-medium">{shares.label}</p>
        </>
      )}
      {looksOutsideRange(factor.value, factor.range_max) ? (
        <p className="m-0 text-[13px] text-ink-2">{messages.boundaryNote}</p>
      ) : null}
    </li>
  );
}

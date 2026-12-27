/** "누른 자리": 고른 100m 칸의 옛 쓰임과 확실함, 지금의 땅, 변화 */
import { useEffect, useId, useRef } from "react";
import { Button } from "@/components/button";
import { PANEL } from "@/components/graph/panel";
import type { OldmapResult } from "@/lib/api/oldmap";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import type { CellValues, Lookup } from "@/lib/oldmap/overlay";
import { Server } from "./server-text";

/** 타일의 번호를 서버가 준 이름으로. 문서에 없는 번호면 null */
export function namesOf(result: OldmapResult, { k, l, n, c }: CellValues) {
  const old = result.classes[k];
  const level = result.test.levels.find((item) => item.level === l);
  const cover = result.covers[n];
  if (!old || !level || !cover) return null;
  const change = c === null ? null : (result.changes.find((item) => item.id === c)?.name ?? null);
  return { old: old.name, level: level.name, now: cover.name, change };
}

interface SpotSectionProps {
  result: OldmapResult;
  /** 아직 누르지 않았으면 null */
  found: Lookup | null;
  /** 땅 쓰임 지도를 받지 못했다. */
  unavailable: boolean;
  onCenter: () => void;
}

function Values({ result, values }: { result: OldmapResult; values: CellValues }) {
  const names = namesOf(result, values);
  if (!names) return <p className="m-0 text-[13px] text-ink-2">{text.spot.nothing}</p>;
  const rows = [
    ["old", text.spot.old, names.old],
    ["level", text.spot.level, names.level],
    ["now", text.spot.now, names.now],
    ["change", text.spot.change, names.change],
  ] as const;
  return (
    <>
      <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
        {rows.map(([key, label, value]) => (
          <div key={key} className="contents">
            <dt className="text-ink-2">{label}</dt>
            <dd className="m-0 min-w-0 font-medium" data-spot={key}>
              {value === null ? <span className="font-normal">{text.spot.noChange}</span> : <Server>{value}</Server>}
            </dd>
          </div>
        ))}
      </dl>
      <p className="m-0 mt-1 text-[13px] text-ink-2">{text.spot.outlined}</p>
    </>
  );
}

export function SpotSection({ result, found, unavailable, onCenter }: SpotSectionProps) {
  const headingId = useId();
  const sectionRef = useRef<HTMLElement>(null);

  // 지도를 누르면 패널 안에서 이 자리가 보이게 옮긴다. 좁은 화면(패널이 따로 스크롤하지 않음)에서는 두어 둔다.
  useEffect(() => {
    const section = sectionRef.current;
    const panel = section?.closest<HTMLElement>("[data-oldmap-panel]");
    if (!found || !section || !panel || window.getComputedStyle(panel).overflowY !== "auto") return;
    const { top, bottom } = section.getBoundingClientRect();
    const box = panel.getBoundingClientRect();
    if (bottom > box.bottom) panel.scrollTop += Math.min(bottom - box.bottom, top - box.top);
    else if (top < box.top) panel.scrollTop -= box.top - top;
  }, [found]);

  return (
    <section ref={sectionRef} aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.spot.heading}
      </h2>
      <Button className="mt-2" onClick={onCenter}>
        {text.spot.center}
      </Button>
      <div role="status" className="mt-2">
        {typeof found === "object" && found !== null && !unavailable ? (
          <Values result={result} values={found} />
        ) : (
          <p className="m-0 text-[13px] text-ink-2">
            {found === null ? text.spot.hint : unavailable ? text.spot.unavailable : found === "none" ? text.spot.nothing : text.spot.waiting}
          </p>
        )}
      </div>
    </section>
  );
}

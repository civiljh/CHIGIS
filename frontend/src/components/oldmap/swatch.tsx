/** 범례와 표의 색 칸, 기호 그림. 장식이며 이름을 늘 옆에 적는다. */
import type { SymbolId } from "@/lib/api/oldmap";
import { SYMBOL_SHAPES } from "@/lib/oldmap/symbols";

const HATCH = "repeating-linear-gradient(135deg, #ffffff 0 2px, transparent 2px 5.66px)";

export function Swatch({ color, hatched = false }: { color: string; hatched?: boolean }) {
  return (
    <span
      aria-hidden="true"
      data-swatch={color}
      data-hatched={hatched ? "" : undefined}
      className="inline-block size-3.5 shrink-0 rounded-[2px] border border-line"
      style={{ backgroundColor: color, ...(hatched ? { backgroundImage: HATCH } : {}) }}
    />
  );
}

export function SymbolIcon({ id }: { id: SymbolId }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" className="shrink-0">
      <path
        d={SYMBOL_SHAPES[id].map(([x1, y1, x2, y2]) => `M${x1} ${y1}L${x2} ${y2}`).join("")}
        fill="none"
        stroke="var(--color-ink)"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

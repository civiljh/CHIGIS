import type { ReactNode } from "react";
import { REFERENCE_COLORS, type ReferenceVisibility } from "@/lib/map/layer-specs";
import { messages } from "@/lib/messages.ko";
import { useMapStore } from "@/lib/store";

const text = messages.references;

/** 지도와 같은 모양의 작은 기호(장식) */
function Symbol({ children }: { children: ReactNode }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 12" className="h-3 w-5 shrink-0">
      {children}
    </svg>
  );
}

const { casing, outline, waterway, boundary } = REFERENCE_COLORS;

const SYMBOLS: Record<keyof ReferenceVisibility, ReactNode> = {
  designated: (
    <Symbol>
      <rect x="2" y="1.5" width="16" height="9" fill="none" stroke={casing} strokeWidth="3" />
      <rect x="2" y="1.5" width="16" height="9" fill="none" stroke={outline} strokeWidth="1.5" />
    </Symbol>
  ),
  protection: (
    <Symbol>
      <rect x="2" y="1.5" width="16" height="9" fill="none" stroke={outline} strokeWidth="1.5" strokeDasharray="3 2" />
    </Symbol>
  ),
  waterways: (
    <Symbol>
      <path d="M1 7c3-4 6-4 9 0s6 4 9 0" fill="none" stroke={waterway} strokeWidth="1.8" />
    </Symbol>
  ),
  boundary: (
    <Symbol>
      <path d="M1 6h18" stroke={boundary} strokeWidth="2" strokeDasharray="5 2" />
    </Symbol>
  ),
};

function Choices({ legend, keys }: { legend: string; keys: readonly (keyof ReferenceVisibility)[] }) {
  const references = useMapStore((state) => state.references);
  const setReference = useMapStore((state) => state.setReference);

  return (
    <fieldset className="m-0 mb-3 min-w-0 border-0 p-0">
      <legend className="mb-1 p-0 text-[14px] font-semibold">{legend}</legend>
      <div className="flex flex-wrap gap-x-4">
        {keys.map((key) => (
          <label key={key} className="flex min-h-8 cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={references[key]}
              onChange={(event) => setReference(key, event.target.checked)}
              className="size-4 shrink-0 accent-accent"
            />
            {SYMBOLS[key]}
            <span>{text[key]}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** 분석 결과와 상관없이 켜고 끄는 참고 레이어. 지도 자료가 있을 때만 보인다. */
export function ReferenceControls() {
  const ready = useMapStore((state) => state.metaState.status === "ready");
  if (!ready) return null;
  return (
    <>
      <Choices legend={text.heritageLegend} keys={["designated", "protection"]} />
      <Choices legend={text.baseLegend} keys={["waterways", "boundary"]} />
    </>
  );
}

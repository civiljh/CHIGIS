import { formatScore } from "@/lib/format";

const PRINT = "[-webkit-print-color-adjust:exact] [print-color-adjust:exact]";

/** 0–100 가로 막대. 장식이며 숫자는 옆의 글자가 전한다. */
export function Meter({ value, fill, marker }: { value: number; fill: string; marker?: Record<string, string> }) {
  const width = Math.min(100, Math.max(0, value));
  return (
    <div aria-hidden="true" className={`h-1.5 overflow-hidden rounded-[2px] bg-surface-2 ${PRINT}`}>
      <div {...marker} className={`h-full ${fill} ${PRINT}`} style={{ width: `${width}%` }} />
    </div>
  );
}

/** 등급이 없는 요소 점수(근접도, 입지 규칙). `ScoreBar`와 같은 배치에 색만 없다. */
export function PlainScore({ label, score }: { label: string; score: number }) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="min-w-0">{label}</span>{" "}
        <span className="font-medium tabular-nums">{formatScore(score)}</span>
      </div>
      <div className="mt-1">
        <Meter value={score} fill="bg-ink-2" />
      </div>
    </div>
  );
}

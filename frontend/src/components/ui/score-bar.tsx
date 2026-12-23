import type { Level, MetricKey } from "@/lib/api";
import { formatScore } from "@/lib/format";
import { PRINT_COLORS, levelFill } from "./fill";
import { uiMessages } from "./messages.ko";

export interface ScoreBarProps {
  metric: MetricKey;
  level: Level;
  /** 0–100 */
  score: number;
  label: string;
}

/** 0–100 가로 막대와 숫자. 막대는 장식이고 화면 낭독기는 글자를 읽는다. */
export function ScoreBar({ metric, level, score, label }: ScoreBarProps) {
  const width = Math.min(100, Math.max(0, score));
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className="min-w-0">{label}</span>{" "}
        <span className="font-medium tabular-nums">{formatScore(score)}</span>{" "}
        <span className="sr-only">{uiMessages.levelOf(level)}</span>
      </div>
      <div aria-hidden="true" className={`mt-1 h-2 overflow-hidden rounded-[2px] bg-surface-2 ${PRINT_COLORS}`}>
        <div className={`h-full ${PRINT_COLORS}`} style={{ ...levelFill(metric, level), width: `${width}%` }} />
      </div>
    </div>
  );
}

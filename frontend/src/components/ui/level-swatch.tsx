import type { Level, MetricKey } from "@/lib/api";
import { PRINT_COLORS, levelFill } from "./fill";

export interface LevelSwatchProps {
  metric: MetricKey;
  level: Level;
  /** 지도의 범례처럼 지도에 칠한 색을 보일 때의 불투명도. 주지 않으면 지표의 색 그대로다. */
  mapOpacity?: number;
}

/** 등급의 색 칸. 장식이므로 읽어 주지 않는다. 뜻은 옆의 글자가 전한다. */
export function LevelSwatch({ metric, level, mapOpacity }: LevelSwatchProps) {
  return (
    <span
      aria-hidden="true"
      className={`inline-block size-3 shrink-0 rounded-[2px] ring-1 ring-inset ring-ink/25 ${PRINT_COLORS}`}
      style={levelFill(metric, level, mapOpacity)}
    />
  );
}

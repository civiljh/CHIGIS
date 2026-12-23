import type { Level, MetricKey } from "@/lib/api";
import { LevelSwatch } from "./level-swatch";

export interface LevelBadgeProps {
  metric: MetricKey;
  level: Level;
  /** 서버가 준 등급 이름 */
  label: string;
}

export function LevelBadge({ metric, level, label }: LevelBadgeProps) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <LevelSwatch metric={metric} level={level} />
      <span>{label}</span>
    </span>
  );
}

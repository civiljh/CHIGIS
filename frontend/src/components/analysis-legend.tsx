import type { ReactNode } from "react";
import { LevelSwatch } from "@/components/ui";
import { levelFill, mapColor } from "@/components/ui/fill";
import type { LevelClass, Metric } from "@/lib/api";
import type { ColorScale } from "@/lib/analysis-view";
import { PALETTES, rangeLabel } from "@/lib/metrics";
import { messages } from "@/lib/messages.ko";

const text = messages.analysis;

/** 분석하지 않은 수면의 빗금. 지도의 hatchPattern()과 같은 색과 기울기 */
const HATCH =
  "repeating-linear-gradient(135deg, rgb(108 122 128 / 0.9) 0 1.5px, rgb(205 215 218 / 0.7) 1.5px 5.5px)";

function NotAnalyzed() {
  return (
    <>
      <span
        aria-hidden="true"
        data-legend="excluded"
        className="inline-block size-3 shrink-0 rounded-[2px] ring-1 ring-inset ring-ink/25 [-webkit-print-color-adjust:exact] [print-color-adjust:exact]"
        style={{ backgroundImage: HATCH }}
      />
      <span>{text.notAnalyzed}</span>
    </>
  );
}

interface LegendProps {
  /** 범례의 이름. 화면에는 라디오 단추의 이름을 쓴다. */
  name: string;
  metric: Metric;
  /** 상위 비율을 덧붙일지(상대 순위인 위험도 계열만) */
  topShare: boolean;
  /** 지도의 불투명도. 색 칸과 색 띠를 지도에 보이는 색으로 칠한다. 수면 빗금은 관계없다. */
  opacity: number;
}

function ClassLegend({ name, metric, topShare, opacity }: LegendProps) {
  const top = metric.classes[metric.classes.length - 1];
  return (
    <ul aria-label={text.legendOf(name)} className="m-0 mt-2 list-none space-y-0.5 p-0">
      {[...metric.classes].reverse().map((item) => (
        <li key={item.level} className="flex items-center gap-2">
          <LevelSwatch metric={metric.key} level={item.level} mapOpacity={opacity} />
          <span className="min-w-[4.5em]">{item.label}</span>
          <span className="tabular-nums text-ink-2">
            {rangeLabel(item, metric.classes)}
            {topShare && item === top ? ` · ${text.topShare(100 - item.min)}` : ""}
          </span>
        </li>
      ))}
      <li className="flex items-center gap-2">
        <NotAnalyzed />
      </li>
    </ul>
  );
}

/** 눈금 글자가 겹치지 않게, 앞 눈금이나 끝 눈금과 가까우면 색 띠 위에 적는다. */
export function tickRows(ticks: readonly number[], widthPx = 236): { value: number; above: boolean }[] {
  const charWidth = 7.5;
  const extent = (value: number, index: number): [number, number] => {
    const width = String(value).length * charWidth;
    const x = (value / 100) * widthPx;
    if (index === 0) return [x, x + width];
    if (index === ticks.length - 1) return [x - width, x];
    return [x - width / 2, x + width / 2];
  };
  const overlaps = (a: [number, number], b: [number, number]) => a[0] < b[1] + 3 && b[0] < a[1] + 3;
  const last = ticks.length - 1;
  const below: [number, number][] = [extent(ticks[0]!, 0), extent(ticks[last]!, last)];
  return ticks.map((value, index) => {
    if (index === 0 || index === last) return { value, above: false };
    const span = extent(value, index);
    if (below.some((other) => overlaps(span, other))) return { value, above: true };
    below.push(span);
    return { value, above: false };
  });
}

function gradient(classes: readonly LevelClass[], colors: readonly string[]): string {
  // 지도의 interpolate 식처럼 각 등급의 가운데 값에 그 색을 둔다.
  const stops = classes.map((item, index) => `${colors[index]} ${(item.min + item.max) / 2}%`);
  return `linear-gradient(to right, ${stops.join(", ")})`;
}

function DotOverlay({ classes }: { classes: readonly LevelClass[] }) {
  // 지도와 같이 4등급부터 밝은 점이다.
  const lightFrom = classes.find((item) => item.level === 4)?.min ?? 100;
  const dots = (level: 1 | 4) => {
    const style = levelFill("uncertainty", level);
    return { backgroundImage: style.backgroundImage, backgroundSize: style.backgroundSize };
  };
  return (
    <>
      <span data-dots="dark" className="absolute inset-y-0 left-0" style={{ width: `${lightFrom}%`, ...dots(1) }} />
      <span data-dots="light" className="absolute inset-y-0 right-0" style={{ width: `${100 - lightFrom}%`, ...dots(4) }} />
    </>
  );
}

function tickStyle(value: number, index: number, count: number): { left: string; transform?: string } {
  if (index === 0) return { left: "0%" };
  if (index === count - 1) return { left: "100%", transform: "translateX(-100%)" };
  return { left: `${value}%`, transform: "translateX(-50%)" };
}

function ContinuousLegend({ name, metric, opacity }: LegendProps) {
  const ticks = [metric.classes[0]!.min, ...metric.classes.map((item) => item.max)];
  const rows = tickRows(ticks);
  const labels = (above: boolean): ReactNode => (
    <div className="relative h-4 text-[13px] leading-4 text-ink-2">
      {rows.map((row, index) =>
        row.above === above ? (
          <span key={row.value} className="absolute top-0 tabular-nums" style={tickStyle(row.value, index, rows.length)}>
            {row.value}
          </span>
        ) : null,
      )}
    </div>
  );
  return (
    <div role="group" aria-label={text.legendOf(name)} className="mt-2">
      {rows.some((row) => row.above) ? labels(true) : null}
      <div
        aria-hidden="true"
        className="relative h-3 overflow-hidden rounded-[2px] ring-1 ring-inset ring-ink/25 [-webkit-print-color-adjust:exact] [print-color-adjust:exact]"
        style={{ backgroundImage: gradient(metric.classes, PALETTES[metric.key].map((color) => mapColor(color, opacity))) }}
      >
        {/* 지도처럼 점은 0%에서만 감춘다. */}
        {metric.key === "uncertainty" && opacity > 0 ? <DotOverlay classes={metric.classes} /> : null}
      </div>
      {labels(false)}
      <p className="m-0 mt-1 flex items-center gap-2">
        <NotAnalyzed />
      </p>
    </div>
  );
}

export function AnalysisLegend({ scale, ...props }: LegendProps & { scale: ColorScale }) {
  return scale === "continuous" ? <ContinuousLegend {...props} /> : <ClassLegend {...props} />;
}

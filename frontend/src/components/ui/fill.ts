import type { CSSProperties } from "react";
import type { Level, MetricKey } from "@/lib/api";
import { PALETTES, UNCERTAINTY_DOTS } from "@/lib/metrics";

/** 배경색으로 뜻을 전하므로 인쇄에서도 남긴다. */
export const PRINT_COLORS = "[-webkit-print-color-adjust:exact] [print-color-adjust:exact]";

/**
 * 범례의 색을 섞는 바탕색. 배경지도(OpenFreeMap Positron)의 땅(#f2f3f0)과 숲(#dce0dc)의 가운데다.
 * 경주는 대부분 숲이라, 땅 색으로만 섞으면 불투명도 40%의 숲 위에서 다른 등급이 더 가깝다.
 * 가운데 색이면 두 곳 모두에서 자기 등급의 범례 색이 가장 가깝다.
 */
export const LEGEND_BACKDROP_COLOR = "#e7eae6";

/** 지도에 `opacity`로 칠한 색이 그 바탕 위에서 보이는 불투명한 색. 범례를 지도와 가까운 색으로 보인다. */
export function mapColor(color: string, opacity: number): string {
  const channel = (hex: string, start: number) => Number.parseInt(hex.slice(start, start + 2), 16);
  const mixed = [1, 3, 5].map((start) =>
    Math.round(channel(color, start) * opacity + channel(LEGEND_BACKDROP_COLOR, start) * (1 - opacity)),
  );
  return `#${mixed.map((value) => value.toString(16).padStart(2, "0")).join("")}`;
}

/**
 * 지표와 등급의 색. 불확실성은 지도처럼 점무늬를 겹친다.
 * `mapOpacity`를 주면 지도에 그 불투명도로 칠한 색이 보이는 대로 돌려준다. 점은 지도처럼 0%에서만 감춘다.
 */
export function levelFill(metric: MetricKey, level: Level, mapOpacity?: number): CSSProperties {
  const paint = PALETTES[metric][level - 1]!;
  const backgroundColor = mapOpacity === undefined ? paint : mapColor(paint, mapOpacity);
  if (metric !== "uncertainty" || mapOpacity === 0) return { backgroundColor };

  const { dark, light, spacingPx, diameterPx } = UNCERTAINTY_DOTS;
  const color = level <= 3 ? dark : light;
  const radius = diameterPx / 2;
  return {
    backgroundColor,
    // 가장자리 0.5px를 흐려 점이 각지지 않게 한다.
    backgroundImage: `radial-gradient(circle, ${color} ${radius}px, transparent ${radius + 0.5}px)`,
    backgroundSize: `${spacingPx}px ${spacingPx}px`,
  };
}

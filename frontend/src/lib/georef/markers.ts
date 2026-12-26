/**
 * 기준점의 모양을 그린 RGBA 그림. 색만으로 뜻을 전하지 않도록 모양으로도 구별한다:
 * 자동 기준점 ● · 옮긴 점 ■ · 더한 점 ▲ · 꺼 둔 점 ○. 바탕 지도에는 글꼴이 없어 글자나 기호 대신 그림을 쓴다.
 */
import type { PatternImage } from "@/lib/map/patterns";

export type MarkerKind = "auto" | "moved" | "added" | "off";
export const MARKER_KINDS: readonly MarkerKind[] = ["auto", "moved", "added", "off"];

export const MARKER_PIXEL_RATIO = 2;
/** 그림 한 변(화소). 화면에서는 절반 크기 */
export const MARKER_SIZE = 28;

/** `globals.css`의 ink, accent, ink-2와 같은 값 */
const COLORS: Readonly<Record<MarkerKind, readonly [number, number, number]>> = {
  auto: [27, 38, 43],
  moved: [10, 102, 82],
  added: [10, 102, 82],
  off: [74, 90, 97],
};
const WHITE: readonly [number, number, number] = [255, 255, 255];
/** 지도 위에서 보이게 하는 흰 테두리의 크기(모양의 몇 배) */
const HALO = 1.45;
/** 모양의 반지름(그림 반지름에 대한 비율). 테두리를 더해도 그림 안에 든다. */
const RADIUS = 0.62;
const SAMPLES = 4;

/** 가운데가 (0, 0)이고 반지름이 1인 좌표에서 `scale`배 크기의 모양 안인가 */
function inside(kind: MarkerKind, x: number, y: number, scale: number): boolean {
  const radius = RADIUS * scale;
  if (kind === "moved") return Math.max(Math.abs(x), Math.abs(y)) <= radius * 0.9;
  if (kind === "added") {
    // 꼭지점이 위를 향한 정삼각형. y는 아래로 늘어난다.
    const size = radius * 1.3;
    return y <= size * 0.5 && y >= -size && Math.abs(x) <= ((y + size) / Math.sqrt(3)) * 1.0;
  }
  return Math.hypot(x, y) <= radius;
}

/** 꺼 둔 점의 안쪽(흰 가운데) */
const hollow = (kind: MarkerKind, x: number, y: number): boolean => kind === "off" && Math.hypot(x, y) <= RADIUS * 0.55;

export function markerImage(kind: MarkerKind, size: number = MARKER_SIZE): PatternImage {
  const data = new Uint8Array(size * size * 4);
  const half = size / 2;
  for (let row = 0; row < size; row += 1) {
    for (let column = 0; column < size; column += 1) {
      let filled = 0;
      let halo = 0;
      for (let sy = 0; sy < SAMPLES; sy += 1) {
        for (let sx = 0; sx < SAMPLES; sx += 1) {
          const x = (column + (sx + 0.5) / SAMPLES - half) / half;
          const y = (row + (sy + 0.5) / SAMPLES - half) / half;
          if (inside(kind, x, y, 1) && !hollow(kind, x, y)) filled += 1;
          else if (inside(kind, x, y, HALO)) halo += 1;
        }
      }
      const covered = filled + halo;
      if (covered === 0) continue;
      const mix = (channel: number): number =>
        Math.round((COLORS[kind][channel]! * filled + WHITE[channel]! * halo) / covered);
      data.set([mix(0), mix(1), mix(2), Math.round((255 * covered) / SAMPLES ** 2)], (row * size + column) * 4);
    }
  }
  return { width: size, height: size, data };
}

export const markerImageId = (kind: MarkerKind): string => `chigis-georef-marker-${kind}`;

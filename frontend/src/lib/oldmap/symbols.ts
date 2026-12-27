/**
 * 기호 점의 모양. 지도에 인쇄된 기호를 본뜬 선 그림이며 색은 모두 같다(칸의 색에 묻히지 않게 흰 테두리를
 * 둔다). 지도와 범례가 같은 선을 쓴다. 좌표는 16×16 칸 안의 선분 `[x1, y1, x2, y2]`다.
 */
import type { SymbolId } from "@/lib/api/oldmap";
import type { PatternImage } from "@/lib/map/patterns";

export type Segment = readonly [x1: number, y1: number, x2: number, y2: number];

export const SYMBOL_SHAPES: Readonly<Record<SymbolId, readonly Segment[]>> = {
  // 논 ⊥⊥
  paddy: [[4.5, 4, 4.5, 11], [2, 11, 7, 11], [11.5, 4, 11.5, 11], [9, 11, 14, 11]],
  // 황무지 ılı
  waste: [[3.5, 7, 3.5, 12], [8, 3, 8, 12], [12.5, 7, 12.5, 12]],
  // 작은 소나무 ψ
  pine: [[8, 3, 8, 13], [3.5, 4, 3.5, 7], [3.5, 7, 8, 10], [12.5, 4, 12.5, 7], [12.5, 7, 8, 10]],
  // 침엽수 Λ
  conifer: [[3, 13, 8, 3], [8, 3, 13, 13]],
  // 활엽수 Q
  broadleaf: [[5, 3, 11, 3], [11, 3, 11, 9], [11, 9, 5, 9], [5, 9, 5, 3], [8, 9, 11, 13]],
  // 삼각점 △
  trig: [[8, 3, 13, 12], [13, 12, 3, 12], [3, 12, 8, 3]],
};

export const SYMBOL_PIXEL_RATIO = 2;
/** 그림 한 변(화소). 화면에서는 절반 크기 */
export const SYMBOL_SIZE = 36;
export const symbolImageId = (id: SymbolId): string => `chigis-oldmap-symbol-${id}`;

const INK = [27, 38, 43] as const;
/** 16칸 기준의 선 반 너비와 흰 테두리를 더한 반 너비 */
const HALF_LINE = 0.8;
const HALF_HALO = 2.2;
const SAMPLES = 4;

function distance(x: number, y: number, [x1, y1, x2, y2]: Segment): number {
  const [dx, dy] = [x2 - x1, y2 - y1];
  const along = Math.max(0, Math.min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)));
  return Math.hypot(x - x1 - along * dx, y - y1 - along * dy);
}

export function symbolImage(id: SymbolId, size: number = SYMBOL_SIZE): PatternImage {
  const data = new Uint8Array(size * size * 4);
  const shape = SYMBOL_SHAPES[id];
  // 테두리가 잘리지 않게 16칸 그림의 둘레에 1칸을 둔다.
  const unit = 18 / size;
  for (let row = 0; row < size; row += 1) {
    for (let column = 0; column < size; column += 1) {
      let ink = 0;
      let halo = 0;
      for (let sy = 0; sy < SAMPLES; sy += 1) {
        for (let sx = 0; sx < SAMPLES; sx += 1) {
          const x = (column + (sx + 0.5) / SAMPLES) * unit - 1;
          const y = (row + (sy + 0.5) / SAMPLES) * unit - 1;
          const nearest = Math.min(...shape.map((segment) => distance(x, y, segment)));
          if (nearest <= HALF_LINE) ink += 1;
          else if (nearest <= HALF_HALO) halo += 1;
        }
      }
      const covered = ink + halo;
      if (covered === 0) continue;
      const mix = (channel: number): number => Math.round((INK[channel]! * ink + 255 * halo) / covered);
      data.set([mix(0), mix(1), mix(2), Math.round((255 * covered) / SAMPLES ** 2)], (row * size + column) * 4);
    }
  }
  return { width: size, height: size, data };
}

/** 확실함이 낮은 칸에 겹치는 흰 빗금. 바탕은 투명해 칸의 색이 그대로 보인다. */
import type { PatternImage } from "@/lib/map/patterns";

/** 화면 1px을 2화소로 그린다. */
export const HATCH_PIXEL_RATIO = 2;
export const HATCH_ID = "chigis-oldmap-hatch";
const SIZE = 16;
const WIDTH = 4;

export function lowHatch(): PatternImage {
  const data = new Uint8Array(SIZE * SIZE * 4);
  for (let row = 0; row < SIZE; row += 1) {
    for (let column = 0; column < SIZE; column += 1) {
      if ((row + column) % SIZE < WIDTH) data.set([255, 255, 255, 255], (row * SIZE + column) * 4);
    }
  }
  return { width: SIZE, height: SIZE, data };
}

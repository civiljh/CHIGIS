/** 어긋남을 지도의 화살표로 만든다. 길이를 실제의 20배로 늘려야 지도에서 보인다. */
import type { LonLatPair, OffsetPair } from "@/lib/api/georef";
import { lengthOf, moveBy } from "./geo";

export const ARROW_SCALE = 20;
/** 머리 길이: 화살 길이의 이 비율까지, 다만 이 길이(m)를 넘지 않는다. */
const HEAD_SHARE = 0.3;
const HEAD_MAX_M = 180;
const HEAD_ANGLE = Math.PI / 6;

export interface Arrow {
  start: LonLatPair;
  tip: LonLatPair;
  /** 머리의 양쪽 끝 */
  barbs: readonly [LonLatPair, LonLatPair];
}

/** `start`에서 어긋남 `[동, 북]` (m)의 `scale`배만큼 가는 화살. 길이가 없으면 null */
export function arrowOf(start: LonLatPair, offset: OffsetPair, scale: number = ARROW_SCALE): Arrow | null {
  const length = lengthOf(offset) * scale;
  if (!(length > 0)) return null;
  const tip = moveBy(start, [offset[0] * scale, offset[1] * scale]);
  const head = Math.min(length * HEAD_SHARE, HEAD_MAX_M);
  // 끝에서 거꾸로 가는 방향을 양쪽으로 30° 벌린다.
  const [ux, uy] = [(offset[0] * scale) / length, (offset[1] * scale) / length];
  const barb = (angle: number): LonLatPair => {
    const [cos, sin] = [Math.cos(angle), Math.sin(angle)];
    return moveBy(tip, [-head * (ux * cos - uy * sin), -head * (ux * sin + uy * cos)]);
  };
  return { start, tip, barbs: [barb(HEAD_ANGLE), barb(-HEAD_ANGLE)] };
}

/** MultiLineString의 좌표: 자루 하나와 머리 하나 */
export function arrowLines({ start, tip, barbs }: Arrow): readonly (readonly LonLatPair[])[] {
  return [
    [start, tip],
    [barbs[0], tip, barbs[1]],
  ];
}

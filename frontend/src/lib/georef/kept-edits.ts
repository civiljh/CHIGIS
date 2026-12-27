/**
 * 고친 기준점 목록을 이 문서가 떠 있는 동안 간직한다. 같은 창에서 지도를 보러 다녀와도 남고,
 * 새로 고치면 버린다(저장하지 않는다). 서버의 기준점이 달라졌으면 앞의 것을 쓰지 않는다.
 */
import type { GeorefPoint } from "@/lib/api/georef";
import { NO_EDITS, type EditState } from "./edit";

let kept: { source: string; edits: EditState } | null = null;

/** 말을 바꾸면 함께 바뀌는 문장(`reason`)은 빼고 견준다. */
const sourceOf = (points: readonly GeorefPoint[]): string =>
  JSON.stringify(points.map((point) => [point.id, point.old, point.target, point.used]));

export function keptEdits(points: readonly GeorefPoint[]): EditState {
  return kept && kept.source === sourceOf(points) ? kept.edits : NO_EDITS;
}

export function keepEdits(points: readonly GeorefPoint[], edits: EditState): void {
  kept = { source: sourceOf(points), edits };
}

/** 시험에서 앞 시험이 남긴 것을 지운다. */
export function forgetEdits(): void {
  kept = null;
}

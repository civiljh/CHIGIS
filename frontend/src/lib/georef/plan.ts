/** `POST /api/v1/georef/fit`에 보낼 것과, 보낸 뒤 고친 것이 있는지(오래된 결과). */
import { MAX_FIT_POINTS, type FitRequest, type TransformId } from "@/lib/api/georef";
import type { SheetEdit } from "./edit";

export interface FitPlan {
  body: FitRequest;
  /** 보낸 점의 열쇠. 답의 `points[i]`와 `details.point`는 이 차례다. */
  keys: readonly string[];
}

export type Planned =
  | { ok: true; plan: FitPlan }
  | { ok: false; problem: "none" | "too_many"; count: number };

/** 켜진 점만 보낸다. 하나도 없거나 너무 많으면 보내지 않는다. */
export function planFit(edit: SheetEdit, transform: TransformId): Planned {
  const enabled = edit.points.filter((point) => point.enabled);
  if (enabled.length === 0) return { ok: false, problem: "none", count: 0 };
  if (enabled.length > MAX_FIT_POINTS) return { ok: false, problem: "too_many", count: enabled.length };
  return {
    ok: true,
    plan: {
      body: {
        sheet: edit.sheet,
        transform,
        points: enabled.map((point) => ({ old: point.old, target: point.target })),
      },
      keys: enabled.map((point) => point.key),
    },
  };
}

/** 두 요청이 같은 답을 내는가 */
export function samePlan(a: FitPlan, b: FitPlan): boolean {
  if (a.body.sheet !== b.body.sheet || a.body.transform !== b.body.transform) return false;
  if (a.keys.length !== b.keys.length) return false;
  return a.keys.every((key, index) => {
    const [first, second] = [a.body.points[index]!, b.body.points[index]!];
    return (
      key === b.keys[index] &&
      first.old[0] === second.old[0] &&
      first.old[1] === second.old[1] &&
      first.target[0] === second.target[0] &&
      first.target[1] === second.target[1]
    );
  });
}

/** 보낸 것(`sent`)이 지금 고친 것과 고른 변환에 맞는가. 아니면 "오래된 결과"다. */
export function isStale(sent: FitPlan, edit: SheetEdit, transform: TransformId): boolean {
  const now = planFit(edit, transform);
  return !now.ok || !samePlan(sent, now.plan);
}

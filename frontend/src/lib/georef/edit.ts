/**
 * 기준점을 고치는 상태. 도엽마다 점의 목록과 되돌리기 기록을 둔다. 저장하지 않으며 이 화면에만 있다.
 * `old`(지금 방식의 자리)는 바뀌지 않는다. 옮기면 `target`만 바뀐다.
 */
import type { GeorefPoint, LonLatPair, PixelPair, PointReason } from "@/lib/api/georef";

export const UNDO_LIMIT = 50;

export interface EditPoint {
  key: string;
  /** 도엽 안의 번호(1부터). 더한 점은 뒤를 잇고 지운 번호는 다시 쓰지 않는다. */
  number: number;
  /** 서버의 기준점 ID. 더한 점은 null */
  id: string | null;
  old: LonLatPair;
  target: LonLatPair;
  /** 처음의 `target`. 옮겼는지와 "처음으로"에 쓴다. */
  first: LonLatPair;
  /** 더한 점의 화소는 다시 계산한 답에서 얻는다(상태 밖에 둔다). */
  pixel: PixelPair | null;
  enabled: boolean;
  moved: boolean;
  added: boolean;
  /** 자동으로 빠진 까닭. 쓰는 점과 더한 점은 null */
  reason: PointReason | null;
}

export interface SheetEdit {
  sheet: string;
  points: readonly EditPoint[];
  initial: readonly EditPoint[];
  past: readonly (readonly EditPoint[])[];
  nextNumber: number;
}

export type EditState = Readonly<Record<string, SheetEdit>>;

export type EditAction =
  | { type: "open"; sheet: string; points: readonly GeorefPoint[] }
  | { type: "toggle"; sheet: string; key: string }
  | { type: "move"; sheet: string; key: string; target: LonLatPair }
  | { type: "add"; sheet: string; old: LonLatPair; target: LonLatPair }
  | { type: "remove"; sheet: string; key: string }
  | { type: "undo"; sheet: string }
  | { type: "reset"; sheet: string };

export const NO_EDITS: EditState = {};

/** 더한 점의 열쇠. 고르기처럼 더하자마자 필요한 곳에서 쓴다. */
export const addedKey = (sheet: string, number: number): string => `${sheet}:add-${number}`;

const samePosition = (a: LonLatPair, b: LonLatPair): boolean => a[0] === b[0] && a[1] === b[1];

/** 자동 기준점을 고칠 점으로. 처음에는 쓰는 점만 켠다. */
export function editPointsOf(sheet: string, points: readonly GeorefPoint[]): readonly EditPoint[] {
  return points
    .filter((point) => point.sheet === sheet)
    .map((point, index) => ({
      key: point.id,
      number: index + 1,
      id: point.id,
      old: point.old,
      target: point.target,
      first: point.target,
      pixel: point.pixel,
      enabled: point.used,
      moved: false,
      added: false,
      reason: point.reason,
    }));
}

function opened(sheet: string, points: readonly GeorefPoint[]): SheetEdit {
  const initial = editPointsOf(sheet, points);
  return { sheet, points: initial, initial, past: [], nextNumber: initial.length + 1 };
}

/** 바꾸기 전의 목록을 기록에 남긴다. 바뀐 것이 없으면 그대로 둔다. */
function changed(edit: SheetEdit, points: readonly EditPoint[], nextNumber: number = edit.nextNumber): SheetEdit {
  if (points === edit.points) return edit;
  return { ...edit, points, nextNumber, past: [...edit.past, edit.points].slice(-UNDO_LIMIT) };
}

/** `key`인 점 하나를 바꾼 목록. 그런 점이 없거나 바뀐 것이 없으면 앞의 목록 */
function updated(
  points: readonly EditPoint[],
  key: string,
  change: (point: EditPoint) => EditPoint,
): readonly EditPoint[] {
  const at = points.findIndex((point) => point.key === key);
  if (at === -1) return points;
  const next = change(points[at]!);
  return next === points[at] ? points : points.map((point, index) => (index === at ? next : point));
}

function apply(edit: SheetEdit, action: Exclude<EditAction, { type: "open" }>): SheetEdit {
  switch (action.type) {
    case "toggle":
      return changed(edit, updated(edit.points, action.key, (point) => ({ ...point, enabled: !point.enabled })));
    case "move":
      return changed(
        edit,
        updated(edit.points, action.key, (point) =>
          samePosition(point.target, action.target)
            ? point
            : { ...point, target: action.target, moved: !point.added && !samePosition(action.target, point.first) },
        ),
      );
    case "add": {
      const number = edit.nextNumber;
      const point: EditPoint = {
        key: addedKey(edit.sheet, number),
        number,
        id: null,
        old: action.old,
        target: action.target,
        first: action.target,
        pixel: null,
        enabled: true,
        moved: false,
        added: true,
        reason: null,
      };
      return changed(edit, [...edit.points, point], number + 1);
    }
    case "remove": {
      // 지울 수 있는 것은 더한 점뿐이다. 자동 기준점은 끈다.
      const kept = edit.points.filter((point) => point.key !== action.key || !point.added);
      return kept.length === edit.points.length ? edit : changed(edit, kept);
    }
    case "undo": {
      const previous = edit.past.at(-1);
      return previous ? { ...edit, points: previous, past: edit.past.slice(0, -1) } : edit;
    }
    case "reset":
      return isPristine(edit) ? edit : changed(edit, edit.initial);
  }
}

export function editReducer(state: EditState, action: EditAction): EditState {
  const current = state[action.sheet];
  if (action.type === "open") return current ? state : { ...state, [action.sheet]: opened(action.sheet, action.points) };
  if (!current) return state;
  const next = apply(current, action);
  return next === current ? state : { ...state, [action.sheet]: next };
}

/** 처음과 같은가(되돌리기를 거쳐 같아진 것도 포함) */
export function isPristine(edit: SheetEdit): boolean {
  if (edit.points === edit.initial) return true;
  return (
    edit.points.length === edit.initial.length &&
    edit.points.every((point, index) => {
      const first = edit.initial[index]!;
      return point.key === first.key && point.enabled === first.enabled && samePosition(point.target, first.target);
    })
  );
}

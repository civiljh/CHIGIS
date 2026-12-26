/**
 * 지도에 그릴 것을 만든다. 지도를 다루지 않는 순수 함수라 시험할 수 있다. 켜지 않은 것은 빈 모음이다.
 * 화살표는 `target`에서 시작해 어긋남의 20배만큼 간다. 지금 방식의 어긋남은 `old − target`, 시험판과
 * 다시 계산한 결과는 `residual`이다. `grid`의 점선은 `from`에서 `to`까지(옮겨지는 방향)의 20배다.
 */
import type { FitResult, GeorefResult, LonLatPair, OffsetPair } from "@/lib/api/georef";
import { arrowLines, arrowOf } from "./arrows";
import type { EditPoint, SheetEdit } from "./edit";
import { offsetBetween } from "./geo";
import { gradeOf } from "./grades";
import type { MarkerKind } from "./markers";

export type View = "now" | "trial";

export interface Feature {
  type: "Feature";
  properties: Readonly<Record<string, string | number | boolean>>;
  geometry:
    | { type: "Point"; coordinates: LonLatPair }
    | { type: "LineString"; coordinates: readonly LonLatPair[] }
    | { type: "MultiLineString"; coordinates: readonly (readonly LonLatPair[])[] }
    | { type: "Polygon"; coordinates: readonly (readonly LonLatPair[])[] };
}

export interface Collection {
  type: "FeatureCollection";
  features: readonly Feature[];
}

export interface MapData {
  cells: Collection;
  outline: Collection;
  grid: Collection;
  arrows: Collection;
  points: Collection;
  summits: Collection;
  /** 고른 점이나 누른 자리의 고리 */
  selected: Collection;
  /** 더하는 중에 고른 옛 지도 위의 자리 */
  pending: Collection;
}

/** 지금 고친 것에 맞는 계산 결과. 오래된 결과는 넘기지 않는다. */
export interface CurrentFit {
  keys: readonly string[];
  result: FitResult;
}

export interface EditView {
  sheet: SheetEdit;
  selected: string | null;
  fit: CurrentFit | null;
  adding: { old: LonLatPair | null } | null;
}

export interface MapInput {
  result: GeorefResult;
  view: View;
  show: { arrows: boolean; errorMap: boolean; summits: boolean };
  edit: EditView | null;
  /** 고치는 중이 아닐 때 누른 자리 */
  picked: LonLatPair | null;
}

const collection = (features: readonly Feature[]): Collection => ({ type: "FeatureCollection", features });
export const EMPTY_COLLECTION: Collection = collection([]);

const point = (coordinates: LonLatPair, properties: Feature["properties"] = {}): Feature => ({
  type: "Feature",
  properties,
  geometry: { type: "Point", coordinates },
});

const ring = (corners: readonly LonLatPair[]): readonly LonLatPair[] => [...corners, corners[0]!];

function arrowFeature(start: LonLatPair, offset: OffsetPair, key: string): Feature | null {
  const arrow = arrowOf(start, offset);
  if (!arrow) return null;
  return { type: "Feature", properties: { key }, geometry: { type: "MultiLineString", coordinates: arrowLines(arrow) } };
}

const present = <T>(items: readonly (T | null)[]): readonly T[] => items.filter((item): item is T => item !== null);

function cellsOf({ result, view, show }: MapInput): Collection {
  if (!show.errorMap) return EMPTY_COLLECTION;
  return collection(
    result.error_map.cells.map((cell, index): Feature => {
      const value = view === "now" ? cell.now_m : cell.trial_m;
      return {
        type: "Feature",
        properties: value === null ? { index, unknown: true } : { index, grade: gradeOf(value) },
        geometry: { type: "Polygon", coordinates: [ring(cell.corners)] },
      };
    }),
  );
}

function summitsOf({ result, view, show }: MapInput): Collection {
  if (!show.summits) return EMPTY_COLLECTION;
  return collection(
    result.summits.map((summit, index) =>
      point(summit.target, {
        index,
        clear: summit.clear,
        grade: gradeOf(view === "now" ? summit.now_m : summit.trial_m),
      }),
    ),
  );
}

/** 고치지 않을 때: 쓰는 자동 기준점과 그 어긋남 */
function autoPoints({ result, view, show }: MapInput): Pick<MapData, "points" | "arrows"> {
  if (!show.arrows) return { points: EMPTY_COLLECTION, arrows: EMPTY_COLLECTION };
  const used = result.points.filter((item) => item.used);
  const arrows = used.map((item) => {
    const offset = view === "now" ? offsetBetween(item.target, item.old) : item.residual;
    return offset ? arrowFeature(item.target, offset, item.id) : null;
  });
  return {
    points: collection(used.map((item) => point(item.target, { key: item.id, kind: "auto" }))),
    arrows: collection(present(arrows)),
  };
}

export function markerKindOf(item: EditPoint): MarkerKind {
  if (!item.enabled) return "off";
  if (item.added) return "added";
  return item.moved ? "moved" : "auto";
}

/** 고칠 때: 이 도엽의 점 모두. 켜진 점에만 화살표를 그린다. */
function editedPoints({ show, edit }: MapInput & { edit: EditView }): Pick<MapData, "points" | "arrows" | "grid"> {
  const { sheet, fit } = edit;
  const points = collection(sheet.points.map((item) => point(item.target, { key: item.key, kind: markerKindOf(item) })));
  if (!show.arrows) return { points, arrows: EMPTY_COLLECTION, grid: EMPTY_COLLECTION };

  const enabled = sheet.points.filter((item) => item.enabled);
  // 지금 결과가 있으면 그 점의 residual, 없으면 지금 방식의 어긋남
  const residualOf = new Map(fit?.keys.map((key, at) => [key, fit.result.points[at]?.residual ?? null] as const));
  const arrows = enabled.map((item) => {
    const offset = fit ? (residualOf.get(item.key) ?? null) : offsetBetween(item.target, item.old);
    return offset ? arrowFeature(item.target, offset, item.key) : null;
  });
  const grid = fit
    ? fit.result.grid.map(({ from, to }, at) =>
        to ? arrowFeature(from, offsetBetween(from, to), `grid-${at}`) : null,
      )
    : [];
  return { points, arrows: collection(present(arrows)), grid: collection(present(grid)) };
}

export function mapData(input: MapInput): MapData {
  const { result, edit, picked } = input;
  const base = { cells: cellsOf(input), summits: summitsOf(input) };
  if (!edit) {
    const { points, arrows } = autoPoints(input);
    return {
      ...base,
      outline: EMPTY_COLLECTION,
      grid: EMPTY_COLLECTION,
      arrows,
      points,
      selected: collection(picked ? [point(picked)] : []),
      pending: EMPTY_COLLECTION,
    };
  }
  const { points, arrows, grid } = editedPoints({ ...input, edit });
  const outline = result.sheets.find((sheet) => sheet.id === edit.sheet.sheet)?.outline;
  const chosen = edit.sheet.points.find((item) => item.key === edit.selected);
  return {
    ...base,
    outline: collection(
      outline ? [{ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: ring(outline) } }] : [],
    ),
    grid,
    arrows,
    points,
    selected: collection(chosen ? [point(chosen.target)] : []),
    pending: collection(edit.adding?.old ? [point(edit.adding.old)] : []),
  };
}

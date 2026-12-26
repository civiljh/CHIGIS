import { describe, expect, it } from "vitest";
import type { FitResult, LonLatPair } from "@/lib/api/georef";
import { editReducer, NO_EDITS, type EditAction, type SheetEdit } from "./edit";
import { offsetBetween } from "./geo";
import { EMPTY_COLLECTION, mapData, markerKindOf, type Collection, type MapInput } from "./map-data";
import { MARKER_KINDS, MARKER_SIZE, markerImage, markerImageId } from "./markers";
import { planFit } from "./plan";
import { makeFitResult, makeGeorefResult, SHEET_IDS } from "./testing";

const result = makeGeorefResult();
const SHEET = SHEET_IDS[0];
const ALL = { arrows: true, errorMap: true, summits: true };

const input = (change: Partial<MapInput> = {}): MapInput => ({
  result,
  view: "now",
  show: ALL,
  edit: null,
  picked: null,
  ...change,
});

const properties = (collection: Collection) => collection.features.map((feature) => feature.properties);

/** 화살표 자루의 [동, 북] (m) */
function shaft(collection: Collection, key: string): readonly [number, number] {
  const feature = collection.features.find((item) => item.properties["key"] === key)!;
  if (feature.geometry.type !== "MultiLineString") throw new Error("화살표가 아닙니다.");
  const [start, tip] = feature.geometry.coordinates[0]!;
  return offsetBetween(start!, tip!) as [number, number];
}

function sheetEdit(...actions: EditAction[]): SheetEdit {
  const opened = editReducer(NO_EDITS, { type: "open", sheet: SHEET, points: result.points });
  return actions.reduce(editReducer, opened)[SHEET]!;
}

describe("고치지 않을 때의 그림", () => {
  it("칸과 확인 지점의 등급은 보는 쪽의 값이다. 모르는 칸은 따로 표시한다", () => {
    const now = mapData(input());
    expect(properties(now.cells)).toEqual([
      { index: 0, grade: 2 },
      { index: 1, grade: 4 },
      { index: 2, unknown: true },
      { index: 3, grade: 1 },
    ]);
    expect(properties(now.summits)).toEqual([
      { index: 0, clear: true, grade: 4 },
      { index: 1, clear: false, grade: 4 },
      { index: 2, clear: true, grade: 1 },
    ]);
    const trial = mapData(input({ view: "trial" }));
    expect(properties(trial.cells).map((item) => item["grade"] ?? "모름")).toEqual([0, 1, "모름", 0]);
    expect(properties(trial.summits).map((item) => item["grade"])).toEqual([0, 4, 3]);
    expect(now.cells.features[0]!.geometry).toMatchObject({ type: "Polygon" });
    // 다각형은 닫힌 고리다.
    const ring = (now.cells.features[0]!.geometry as unknown as { coordinates: LonLatPair[][] }).coordinates[0]!;
    expect(ring).toHaveLength(5);
    expect(ring[4]).toEqual(ring[0]);
  });

  it("화살표는 쓰는 점에서만, 지금 방식은 old − target, 시험판은 residual의 20배", () => {
    const now = mapData(input());
    expect(now.points.features).toHaveLength(15);
    expect(now.arrows.features).toHaveLength(15);
    expect(shaft(now.arrows, "1-01-01")[0]).toBeCloseTo(30 * 20, -1);
    expect(shaft(now.arrows, "1-01-01")[1]).toBeCloseTo(40 * 20, -1);
    const trial = mapData(input({ view: "trial" }));
    expect(shaft(trial.arrows, "1-01-01")[0]).toBeCloseTo(6 * 20, -1);
    expect(shaft(trial.arrows, "1-01-01")[1]).toBeCloseTo(-8 * 20, -1);
    expect(properties(now.points).every((item) => item["kind"] === "auto")).toBe(true);
  });

  it("켜지 않은 것은 빈 자료다", () => {
    const data = mapData(input({ show: { arrows: false, errorMap: false, summits: false } }));
    for (const collection of Object.values(data)) expect(collection).toEqual(EMPTY_COLLECTION);
  });

  it("누른 점에는 고리를 그린다", () => {
    const picked: LonLatPair = [129.1, 35.92];
    expect(mapData(input({ picked })).selected.features[0]!.geometry).toEqual({ type: "Point", coordinates: picked });
    expect(mapData(input()).selected).toEqual(EMPTY_COLLECTION);
  });
});

describe("고치는 중의 그림", () => {
  const view = (edit: SheetEdit, change: Partial<NonNullable<MapInput["edit"]>> = {}): MapInput =>
    input({ edit: { sheet: edit, selected: null, fit: null, adding: null, ...change } });

  it("그 도엽의 점을 모두 모양으로 나누고, 켜진 점에만 화살표를 그린다", () => {
    const edit = sheetEdit(
      { type: "toggle", sheet: SHEET, key: "1-01-02" },
      { type: "move", sheet: SHEET, key: "1-01-03", target: [129.1001, 35.8901] },
      { type: "add", sheet: SHEET, old: [129.11, 35.9], target: [129.1101, 35.9] },
    );
    const data = mapData(view(edit));
    expect(properties(data.points).map((item) => item["kind"])).toEqual(["auto", "off", "moved", "auto", "off", "off", "added"]);
    expect(properties(data.arrows).map((item) => item["key"])).toEqual(["1-01-01", "1-01-03", "1-01-04", `${SHEET}:add-7`]);
    expect(data.grid).toEqual(EMPTY_COLLECTION);
    expect(edit.points.map(markerKindOf)).toEqual(["auto", "off", "moved", "auto", "off", "off", "added"]);
    // 도곽의 테두리(닫힌 선)
    const outline = data.outline.features[0]!.geometry as { type: string; coordinates: LonLatPair[] };
    expect(outline.type).toBe("LineString");
    expect(outline.coordinates).toHaveLength(5);
  });

  it("맞는 결과가 있으면 화살표는 다시 계산한 residual이고 옮겨지는 방향을 점선으로 그린다", () => {
    const edit = sheetEdit();
    const planned = planFit(edit, "tps");
    if (!planned.ok) throw new Error("보낼 것이 있어야 한다");
    const fit: FitResult = makeFitResult(planned.plan.body);
    const data = mapData(view(edit, { fit: { keys: planned.plan.keys, result: fit } }));
    expect(shaft(data.arrows, "1-01-01")[0]).toBeCloseTo(10 * 20, -1);
    expect(shaft(data.arrows, "1-01-01")[1]).toBeCloseTo(-15 * 20, -1);
    // to가 없는 칸은 그리지 않는다.
    expect(data.grid.features).toHaveLength(2);
    const [from, to] = [fit.grid[0]!.from, fit.grid[0]!.to!];
    const correction = offsetBetween(from, to);
    expect(shaft(data.grid, "grid-0")[0]).toBeCloseTo(correction[0] * 20, -1);
  });

  it("고른 점의 고리와 더하는 중의 옛 지도 자리. 화살표를 끄면 점만 남는다", () => {
    const edit = sheetEdit();
    const old: LonLatPair = [129.12, 35.9];
    const data = mapData({ ...view(edit, { selected: "1-01-02", adding: { old } }), show: { ...ALL, arrows: false } });
    expect(data.selected.features[0]!.geometry).toEqual({ type: "Point", coordinates: edit.points[1]!.target });
    expect(data.pending.features[0]!.geometry).toEqual({ type: "Point", coordinates: old });
    expect(data.points.features).toHaveLength(6);
    expect(data.arrows).toEqual(EMPTY_COLLECTION);
  });
});

describe("점의 모양", () => {
  const pixel = (image: ReturnType<typeof markerImage>, column: number, row: number): number[] => {
    const at = (row * image.width + column) * 4;
    return [...image.data.slice(at, at + 4)];
  };

  it("네 가지가 모두 다르고, 꺼 둔 점은 가운데가 희다", () => {
    const images = MARKER_KINDS.map((kind) => markerImage(kind));
    for (const image of images) {
      expect([image.width, image.height]).toEqual([MARKER_SIZE, MARKER_SIZE]);
      expect(pixel(image, 0, 0)[3]).toBe(0);
    }
    const shapes = images.map((image) => image.data.join(","));
    expect(new Set(shapes).size).toBe(4);
    const middle = MARKER_SIZE / 2;
    expect(pixel(markerImage("auto"), middle, middle)).toEqual([27, 38, 43, 255]);
    expect(pixel(markerImage("moved"), middle, middle)).toEqual([10, 102, 82, 255]);
    expect(pixel(markerImage("off"), middle, middle)).toEqual([255, 255, 255, 255]);
    expect(markerImageId("added")).toBe("chigis-georef-marker-added");
  });
});

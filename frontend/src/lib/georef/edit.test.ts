import { describe, expect, it } from "vitest";
import { MAX_FIT_POINTS, type LonLatPair } from "@/lib/api/georef";
import { addedKey, editPointsOf, editReducer, isPristine, NO_EDITS, UNDO_LIMIT, type EditAction, type EditState } from "./edit";
import { isStale, planFit, samePlan } from "./plan";
import { makeGeorefResult, SHEET_IDS } from "./testing";

const SHEET = SHEET_IDS[0];
const result = makeGeorefResult();
const KEY = "1-01-01";

const run = (state: EditState, ...actions: EditAction[]): EditState => actions.reduce(editReducer, state);
const opened = (sheet: string = SHEET): EditState => editReducer(NO_EDITS, { type: "open", sheet, points: result.points });
const edit = (state: EditState) => state[SHEET]!;
const point = (state: EditState, key: string) => edit(state).points.find((item) => item.key === key)!;
const moved: LonLatPair = [129.1001, 35.9201];

describe("고칠 점의 목록", () => {
  it("그 도엽의 점만, 쓰는 점만 켜고, 도엽 안의 번호를 붙인다", () => {
    const points = editPointsOf(SHEET_IDS[1], result.points);
    expect(points.map((item) => item.number)).toEqual([1, 2, 3, 4, 5, 6]);
    expect(points.map((item) => item.enabled)).toEqual([true, true, true, false, false, false]);
    expect(points.map((item) => item.reason)).toEqual([null, null, null, "outlier", "weak", "ambiguous"]);
    expect(points[0]).toMatchObject({ key: "2-01-01", id: "2-01-01", moved: false, added: false });
    expect(points[0]!.first).toEqual(points[0]!.target);
  });

  it("다시 열어도 고친 것이 남고, 다른 도엽은 따로다", () => {
    const state = run(opened(), { type: "toggle", sheet: SHEET, key: KEY });
    expect(editReducer(state, { type: "open", sheet: SHEET, points: result.points })).toBe(state);
    const two = editReducer(state, { type: "open", sheet: SHEET_IDS[1], points: result.points });
    expect(point(two, KEY).enabled).toBe(false);
    expect(two[SHEET_IDS[1]]!.points.filter((item) => item.enabled)).toHaveLength(3);
  });

  it("열지 않은 도엽의 일은 아무것도 바꾸지 않는다", () => {
    expect(editReducer(NO_EDITS, { type: "toggle", sheet: SHEET, key: KEY })).toBe(NO_EDITS);
  });
});

describe("고치기", () => {
  it("끄고 켠다. 없는 점은 아무것도 바꾸지 않는다", () => {
    const off = run(opened(), { type: "toggle", sheet: SHEET, key: KEY });
    expect(point(off, KEY).enabled).toBe(false);
    expect(edit(off).past).toHaveLength(1);
    expect(run(off, { type: "toggle", sheet: SHEET, key: "없는 점" })).toBe(off);
  });

  it("옮기면 target만 바뀌고 옮김 표시가 붙는다. 처음 자리로 돌리면 사라진다", () => {
    const before = opened();
    const after = run(before, { type: "move", sheet: SHEET, key: KEY, target: moved });
    expect(point(after, KEY)).toMatchObject({ target: moved, moved: true });
    expect(point(after, KEY).old).toEqual(point(before, KEY).old);
    const back = run(after, { type: "move", sheet: SHEET, key: KEY, target: point(before, KEY).target });
    expect(point(back, KEY).moved).toBe(false);
    // 같은 자리로 옮기는 것은 일이 아니다.
    expect(run(after, { type: "move", sheet: SHEET, key: KEY, target: moved })).toBe(after);
  });

  it("더한 점은 번호를 잇고 켜지며 지울 수 있다. 자동 기준점은 지울 수 없다", () => {
    const added = run(opened(), { type: "add", sheet: SHEET, old: [129.11, 35.9], target: [129.1101, 35.9] });
    const key = addedKey(SHEET, 7);
    expect(point(added, key)).toMatchObject({ number: 7, id: null, enabled: true, added: true, pixel: null });
    // 더한 점은 옮겨도 "옮김"이 아니다.
    const nudged = run(added, { type: "move", sheet: SHEET, key, target: [129.112, 35.9] });
    expect(point(nudged, key).moved).toBe(false);
    const removed = run(added, { type: "remove", sheet: SHEET, key });
    expect(edit(removed).points).toHaveLength(6);
    // 지운 번호는 다시 쓰지 않는다.
    const again = run(removed, { type: "add", sheet: SHEET, old: [129.11, 35.9], target: [129.11, 35.9] });
    expect(edit(again).points.at(-1)!.number).toBe(8);
    expect(run(added, { type: "remove", sheet: SHEET, key: KEY })).toBe(added);
  });

  it("되돌리기는 하나씩, 처음으로는 한 번에. 처음으로도 되돌릴 수 있다", () => {
    const one = run(opened(), { type: "toggle", sheet: SHEET, key: KEY });
    const two = run(one, { type: "move", sheet: SHEET, key: "1-01-02", target: moved });
    const back = run(two, { type: "undo", sheet: SHEET });
    expect(edit(back).points).toBe(edit(one).points);
    expect(edit(run(back, { type: "undo", sheet: SHEET })).points).toBe(edit(back).initial);
    const nothing = opened();
    expect(run(nothing, { type: "undo", sheet: SHEET })).toBe(nothing);

    const reset = run(two, { type: "reset", sheet: SHEET });
    expect(isPristine(edit(reset))).toBe(true);
    expect(edit(run(reset, { type: "undo", sheet: SHEET })).points).toBe(edit(two).points);
    expect(run(reset, { type: "reset", sheet: SHEET })).toBe(reset);
  });

  it(`되돌리기 기록은 ${UNDO_LIMIT}개까지`, () => {
    let state = opened();
    for (let index = 0; index < UNDO_LIMIT + 5; index += 1) state = run(state, { type: "toggle", sheet: SHEET, key: KEY });
    expect(edit(state).past).toHaveLength(UNDO_LIMIT);
  });

  it("두 번 끄면 처음과 같다", () => {
    const twice = run(opened(), { type: "toggle", sheet: SHEET, key: KEY }, { type: "toggle", sheet: SHEET, key: KEY });
    expect(isPristine(edit(twice))).toBe(true);
    expect(isPristine(edit(opened()))).toBe(true);
    expect(isPristine(edit(run(twice, { type: "add", sheet: SHEET, old: moved, target: moved })))).toBe(false);
  });
});

describe("보낼 것과 오래된 결과", () => {
  it("켜진 점만 차례대로 보낸다", () => {
    const state = run(opened(), { type: "toggle", sheet: SHEET, key: "1-01-02" });
    const planned = planFit(edit(state), "tps");
    expect(planned.ok).toBe(true);
    if (!planned.ok) return;
    expect(planned.plan.keys).toEqual(["1-01-01", "1-01-03", "1-01-04"]);
    expect(planned.plan.body).toEqual({
      sheet: SHEET,
      transform: "tps",
      points: ["1-01-01", "1-01-03", "1-01-04"].map((key) => ({ old: point(state, key).old, target: point(state, key).target })),
    });
  });

  it("켜진 점이 없거나 400개를 넘으면 보내지 않는다", () => {
    let state = opened();
    for (const key of ["1-01-01", "1-01-02", "1-01-03", "1-01-04"]) state = run(state, { type: "toggle", sheet: SHEET, key });
    expect(planFit(edit(state), "tps")).toEqual({ ok: false, problem: "none", count: 0 });

    let many = opened();
    for (let index = 0; index < MAX_FIT_POINTS - 3; index += 1) {
      many = run(many, { type: "add", sheet: SHEET, old: moved, target: moved });
    }
    expect(planFit(edit(many), "tps")).toEqual({ ok: false, problem: "too_many", count: MAX_FIT_POINTS + 1 });
    const one = run(many, { type: "toggle", sheet: SHEET, key: KEY });
    expect(planFit(edit(one), "tps").ok).toBe(true);
  });

  it("보낸 뒤에 점이나 변환을 바꾸면 오래된 결과이고, 되돌리면 다시 맞다", () => {
    const state = opened();
    const planned = planFit(edit(state), "tps");
    if (!planned.ok) throw new Error("보낼 것이 있어야 한다");
    const { plan } = planned;
    expect(isStale(plan, edit(state), "tps")).toBe(false);
    expect(isStale(plan, edit(state), "affine")).toBe(true);
    const toggled = run(state, { type: "toggle", sheet: SHEET, key: KEY });
    expect(isStale(plan, edit(toggled), "tps")).toBe(true);
    const nudged = run(state, { type: "move", sheet: SHEET, key: KEY, target: moved });
    expect(isStale(plan, edit(nudged), "tps")).toBe(true);
    expect(isStale(plan, edit(run(toggled, { type: "undo", sheet: SHEET })), "tps")).toBe(false);
    expect(samePlan(plan, plan)).toBe(true);
  });
});

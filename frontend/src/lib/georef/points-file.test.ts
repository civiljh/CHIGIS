import { describe, expect, it } from "vitest";
import type { EditPoint, SheetEdit } from "./edit";
import { POINTS_MIME_TYPE, pointsFile, pointsFileName } from "./points-file";

const base = { first: [129, 36] as const, moved: false, added: false, reason: null };

/** 손으로 계산한 두 점: 웹 메르카토르(R=6378137)와 반 화소를 더하고 y의 부호를 바꾼 값 */
const AUTO: EditPoint = {
  ...base,
  key: "a",
  number: 1,
  id: "a",
  old: [129, 36],
  target: [129, 36],
  pixel: [1000.5, 800.5],
  enabled: true,
};
const OFF: EditPoint = {
  ...base,
  key: "b",
  number: 2,
  id: "b",
  old: [129.5, 35.75],
  target: [129.5, 35.75],
  pixel: [0, 0],
  enabled: false,
};
const ADDED: EditPoint = { ...AUTO, key: "s:add-3", number: 3, id: null, pixel: null, added: true };

const sheetOf = (...points: EditPoint[]): SheetEdit => ({
  sheet: "test-sheet-1",
  points,
  initial: points,
  past: [],
  nextNumber: points.length + 1,
});

const HEADER = "#CRS: EPSG:3857\nmapX,mapY,sourceX,sourceY,enable,dX,dY,residual\n";

describe("QGIS .points 파일", () => {
  it("머리글과 점마다 한 줄. 끈 점은 enable 0으로 함께 넣는다", () => {
    const file = pointsFile(sheetOf(AUTO, OFF), {});
    expect(file.missing).toEqual([]);
    expect(file.text).toBe(
      `${HEADER}14360214.312,4300621.372,1001.0,-801.0,1,0,0,0\n14415874.058,4266276.060,0.5,-0.5,0,0,0,0\n`,
    );
  });

  it("더한 점의 화소는 다시 계산한 답에서 얻는다", () => {
    const file = pointsFile(sheetOf(ADDED), { "s:add-3": [2000.2, 1500.2] });
    expect(file.text).toBe(`${HEADER}14360214.312,4300621.372,2000.7,-1500.7,1,0,0,0\n`);
  });

  it("화소를 모르는 점이 있으면 만들지 않고 알린다", () => {
    const file = pointsFile(sheetOf(AUTO, ADDED), {});
    expect(file.text).toBeNull();
    expect(file.missing).toEqual([ADDED]);
  });

  it("파일 이름은 도엽 ID.jpg.points이고 글 형식이다", () => {
    expect(pointsFileName("test-sheet-1")).toBe("test-sheet-1.jpg.points");
    expect(POINTS_MIME_TYPE).toBe("text/plain;charset=utf-8");
  });
});

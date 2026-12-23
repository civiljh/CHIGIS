import { describe, expect, it } from "vitest";
import type { Bounds } from "@/lib/api";
import {
  FALLBACK_STUDY_BOUNDS,
  emptyCoordinateForm,
  parseCoordinates,
  type CoordinateForm,
} from "@/lib/zone/coordinates";

const form = (overrides: Partial<CoordinateForm> = {}): CoordinateForm => ({
  lon: "129.219",
  lat: "35.8347",
  width: "300",
  height: "200",
  ...overrides,
});

const parse = (overrides: Partial<CoordinateForm> = {}, bounds: Bounds = FALLBACK_STUDY_BOUNDS) =>
  parseCoordinates(form(overrides), bounds);

describe("좌표로 만들기 입력", () => {
  it("처음에는 모두 비어 있다", () => {
    expect(emptyCoordinateForm()).toEqual({ lon: "", lat: "", width: "", height: "" });
  });

  it("중심 좌표와 크기를 읽는다(쉼표 허용)", () => {
    expect(parse({ width: "1,500", height: " 250.5 " })).toEqual({
      ok: true,
      center: { lon: 129.219, lat: 35.8347 },
      widthM: 1500,
      heightM: 250.5,
    });
  });

  it("빈칸은 칸마다 알린다", () => {
    expect(parseCoordinates(emptyCoordinateForm(), FALLBACK_STUDY_BOUNDS)).toEqual({
      ok: false,
      errors: {
        lon: "중심 경도를 넣어 주세요.",
        lat: "중심 위도를 넣어 주세요.",
        width: "가로 길이를 넣어 주세요.",
        height: "세로 길이를 넣어 주세요.",
      },
    });
  });

  it.each(["lon", "lat", "width", "height"] as const)("%s가 숫자가 아니면 알린다", (field) => {
    expect(parse({ [field]: "백" })).toEqual({ ok: false, errors: { [field]: "숫자로 넣어 주세요." } });
  });

  it("경주시를 벗어난 좌표를 알린다(경도와 위도를 바꿔 넣은 경우 포함)", () => {
    expect(parse({ lon: "35.8347", lat: "129.219" })).toEqual({
      ok: false,
      errors: {
        lon: "경주시 범위(128.97–129.56) 안의 경도를 넣어 주세요.",
        lat: "경주시 범위(35.63–36.09) 안의 위도를 넣어 주세요.",
      },
    });
  });

  it("범위의 끝값은 받는다", () => {
    expect(parse({ lon: "128.97", lat: "36.09" }).ok).toBe(true);
    expect(parse({ lon: "129.56", lat: "35.63" }).ok).toBe(true);
  });

  it("분석 정보의 범위가 있으면 그것을 쓴다(표시는 좁아지지 않게 넓혀 적는다)", () => {
    const bounds: Bounds = [128.97, 35.633, 129.555, 36.08];

    expect(parse({ lon: "129.5551", lat: "36.0801" }, bounds)).toEqual({
      ok: false,
      errors: {
        lon: "경주시 범위(128.97–129.56) 안의 경도를 넣어 주세요.",
        lat: "경주시 범위(35.63–36.08) 안의 위도를 넣어 주세요.",
      },
    });
    expect(parse({ lon: "129.555", lat: "35.633" }, bounds).ok).toBe(true);
  });

  const SIDE = "1–20,000m 사이로 넣어 주세요.";

  it.each(["0", "0.9", "-10", "20,001"])("한 변이 %s이면 너무 작거나 크다", (side) => {
    expect(parse({ width: side })).toEqual({ ok: false, errors: { width: SIDE } });
  });

  it.each([
    ["5", "5"],
    ["99", "1"],
    ["20,000", "20,000"],
    ["10,001", "10,000"],
  ])("넓이가 100㎡–100㎢를 벗어나면 알린다(%s × %s)", (width, height) => {
    expect(parse({ width, height })).toEqual({
      ok: false,
      errors: { height: "가로 × 세로가 100㎡–100㎢가 되게 넣어 주세요." },
    });
  });

  it.each([
    ["10", "10"],
    ["100", "1"],
    ["10,000", "9,990"],
    ["20,000", "4,995"],
  ])("넓이의 끝값은 받는다(%s × %s)", (width, height) => {
    expect(parse({ width, height }).ok).toBe(true);
  });

  // 가로×세로가 100㎢이면 서버의 투영 면적은 아주 조금 넘어 거절된다(1단계 확인: 36곳 모두). 만들기 전에 막는다.
  it.each([
    ["10,000", "10,000"],
    ["20,000", "5,000"],
    ["9,999", "9,999"],
  ])("화면에서 잰 면적이 상한 바로 아래를 넘으면 만들지 않는다(%s × %s)", (width, height) => {
    expect(parse({ width, height })).toEqual({
      ok: false,
      errors: { height: "가로 × 세로가 100㎡–100㎢가 되게 넣어 주세요." },
    });
  });
});

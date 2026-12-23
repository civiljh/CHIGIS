import { describe, expect, it } from "vitest";
import { emptyConditionForm, parseConditions, type ConditionField, type ConditionForm } from "@/lib/zone/conditions";
import { parseNumber } from "@/lib/zone/numbers";

const form = (overrides: Partial<ConditionForm> = {}): ConditionForm => ({
  ...emptyConditionForm(),
  developmentType: "housing",
  ...overrides,
});

describe("숫자 입력 읽기", () => {
  it.each([
    ["", null],
    ["   ", null],
    ["0", 0],
    ["12000", 12_000],
    ["12,000", 12_000],
    [" 3,000.5 ", 3000.5],
    ["100,000,000", 100_000_000],
    ["+5", 5],
    ["-5", -5],
  ])("%o → %s", (text, expected) => {
    expect(parseNumber(text)).toBe(expected);
  });

  it.each(["abc", "12a", "1,2000", "12,00", ",100", "1 000", "1e3", "0x10", "Infinity", "12.", ".5", "--1", "１２"])(
    "%o는 숫자가 아니다",
    (text) => {
      expect(parseNumber(text)).toBeUndefined();
    },
  );
});

describe("개발 조건 확인", () => {
  it("처음에는 주변 거리만 500이고 나머지는 비어 있다", () => {
    expect(emptyConditionForm()).toEqual({
      developmentType: "",
      buildingArea: "",
      infrastructureArea: "",
      floorsAbove: "",
      floorsBelow: "",
      excavationDepth: "",
      buffer: "500",
    });
  });

  it("빈칸은 0이 아니라 null이고, 주변 거리를 비우면 500으로 본다", () => {
    expect(parseConditions(form({ buffer: "" }))).toEqual({
      ok: true,
      buffer: 500,
      conditions: {
        development_type: "housing",
        building_area_m2: null,
        infrastructure_area_m2: null,
        floors_above: null,
        floors_below: null,
        excavation_depth_m: null,
      },
    });
  });

  it("적은 0은 0으로 보낸다", () => {
    const parsed = parseConditions(form({ buildingArea: "0", floorsBelow: "0", excavationDepth: "0" }));

    expect(parsed).toMatchObject({
      ok: true,
      conditions: { building_area_m2: 0, floors_below: 0, excavation_depth_m: 0, infrastructure_area_m2: null },
    });
  });

  it("쉼표가 든 숫자를 받아들인다", () => {
    const parsed = parseConditions(
      form({ buildingArea: "12,000", infrastructureArea: "3,000.5", floorsAbove: "15", excavationDepth: "8.5", buffer: "1,000" }),
    );

    expect(parsed).toMatchObject({
      ok: true,
      buffer: 1000,
      conditions: {
        building_area_m2: 12_000,
        infrastructure_area_m2: 3000.5,
        floors_above: 15,
        excavation_depth_m: 8.5,
      },
    });
  });

  it.each([
    ["buildingArea", "0", "100,000,000"],
    ["infrastructureArea", "0", "100,000,000"],
    ["floorsAbove", "0", "200"],
    ["floorsBelow", "0", "200"],
    ["excavationDepth", "0", "1,000"],
    ["buffer", "100", "1000"],
  ] as const)("%s: 범위의 끝값 %s와 %s는 받는다", (field, low, high) => {
    expect(parseConditions(form({ [field]: low })).ok).toBe(true);
    expect(parseConditions(form({ [field]: high })).ok).toBe(true);
  });

  const AREA = "0–100,000,000㎡ 사이로 넣어 주세요.";
  const FLOORS = "0–200 사이의 정수로 넣어 주세요.";
  const DEPTH = "0–1,000m 사이로 넣어 주세요.";
  const BUFFER = "100–1,000m 사이의 정수로 넣어 주세요.";

  it.each<[ConditionField, string, string]>([
    ["buildingArea", "-1", AREA],
    ["buildingArea", "100,000,000.1", AREA],
    ["infrastructureArea", "-0.5", AREA],
    ["floorsAbove", "201", FLOORS],
    ["floorsAbove", "1.5", FLOORS],
    ["floorsBelow", "-1", FLOORS],
    ["excavationDepth", "1000.1", DEPTH],
    ["excavationDepth", "-1", DEPTH],
    ["buffer", "99", BUFFER],
    ["buffer", "1001", BUFFER],
    ["buffer", "500.5", BUFFER],
    ["buffer", "0", BUFFER],
    ["buildingArea", "많이", "숫자로 넣어 주세요. 예: 12,000"],
    ["buffer", "오백", "숫자로 넣어 주세요. 예: 12,000"],
  ])("%s에 %o를 넣으면 그 칸의 오류를 알린다", (field, value, message) => {
    expect(parseConditions(form({ [field]: value }))).toEqual({ ok: false, errors: { [field]: message } });
  });

  it("개발 유형은 골라야 한다", () => {
    expect(parseConditions(form({ developmentType: "" }))).toEqual({
      ok: false,
      errors: { developmentType: "개발 유형을 골라 주세요." },
    });
  });

  it("오류를 한 번에 모두 알린다", () => {
    const parsed = parseConditions(form({ developmentType: "", buildingArea: "-1", buffer: "5" }));

    expect(parsed).toMatchObject({ ok: false });
    expect(Object.keys(parsed.ok ? {} : parsed.errors).sort()).toEqual(["buffer", "buildingArea", "developmentType"]);
  });
});

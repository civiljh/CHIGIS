/** 개발 조건과 주변 거리의 입력값. 입력한 글자를 그대로 두고, 보낼 때 읽어 확인한다. */
import type { DevelopmentType, ZoneConditions } from "@/lib/api";
import { zoneMessages } from "./messages";
import { parseNumber } from "./numbers";

export const DEVELOPMENT_TYPES: readonly DevelopmentType[] = [
  "housing",
  "commercial",
  "industrial",
  "road",
  "public",
  "energy",
  "other",
];

/** 주변 거리를 비우면 쓰는 값(서버의 기본값과 같다). */
export const DEFAULT_BUFFER_M = 500;

export interface ConditionForm {
  developmentType: DevelopmentType | "";
  buildingArea: string;
  infrastructureArea: string;
  floorsAbove: string;
  floorsBelow: string;
  excavationDepth: string;
  buffer: string;
}

export type ConditionField = keyof ConditionForm;
export type FieldErrors = Partial<Record<ConditionField, string>>;

export function emptyConditionForm(): ConditionForm {
  return {
    developmentType: "",
    buildingArea: "",
    infrastructureArea: "",
    floorsAbove: "",
    floorsBelow: "",
    excavationDepth: "",
    buffer: String(DEFAULT_BUFFER_M),
  };
}

export function isDevelopmentType(value: unknown): value is DevelopmentType {
  return DEVELOPMENT_TYPES.includes(value as DevelopmentType);
}

type NumberField = Exclude<ConditionField, "developmentType">;

interface Range {
  min: number;
  max: number;
  integer: boolean;
  /** 범위를 벗어났을 때의 문장. 확인할 때 읽는다. */
  message: "areaRange" | "floorsRange" | "depthRange" | "bufferRange";
}

const messages = zoneMessages.conditions;
const AREA: Range = { min: 0, max: 100_000_000, integer: false, message: "areaRange" };
const FLOORS: Range = { min: 0, max: 200, integer: true, message: "floorsRange" };

/** 허용 범위는 API.md 6장의 표와 같다. */
const RANGES: Readonly<Record<NumberField, Range>> = {
  buildingArea: AREA,
  infrastructureArea: AREA,
  floorsAbove: FLOORS,
  floorsBelow: FLOORS,
  excavationDepth: { min: 0, max: 1000, integer: false, message: "depthRange" },
  buffer: { min: 100, max: 1000, integer: true, message: "bufferRange" },
};

export type ParsedConditions =
  | { ok: true; buffer: number; conditions: Required<ZoneConditions> }
  | { ok: false; errors: FieldErrors };

/** 빈칸은 0이 아니라 null이다. 주변 거리만은 비우면 기본값을 쓴다(서버가 null을 받지 않는다). */
export function parseConditions(form: ConditionForm): ParsedConditions {
  const errors: FieldErrors = {};

  const read = (field: NumberField): number | null => {
    const { min, max, integer, message } = RANGES[field];
    const value = parseNumber(form[field]);
    if (value === null) return null;
    if (value === undefined) errors[field] = messages.notNumber;
    else if (value < min || value > max || (integer && !Number.isInteger(value))) errors[field] = messages[message];
    else return value;
    return null;
  };

  const developmentType = form.developmentType;
  if (developmentType === "") errors.developmentType = messages.typeRequired;
  const buildingArea = read("buildingArea");
  const infrastructureArea = read("infrastructureArea");
  const floorsAbove = read("floorsAbove");
  const floorsBelow = read("floorsBelow");
  const excavationDepth = read("excavationDepth");
  const buffer = read("buffer") ?? DEFAULT_BUFFER_M;

  if (developmentType === "" || Object.keys(errors).length > 0) return { ok: false, errors };
  return {
    ok: true,
    buffer,
    conditions: {
      development_type: developmentType,
      building_area_m2: buildingArea,
      infrastructure_area_m2: infrastructureArea,
      floors_above: floorsAbove,
      floors_below: floorsBelow,
      excavation_depth_m: excavationDepth,
    },
  };
}

/** "좌표로 만들기"의 입력값 확인 */
import type { Bounds, LonLat } from "@/lib/api";
import { measurePolygon, rectangleAround } from "./geometry";
import { zoneMessages } from "./messages";
import { parseNumber } from "./numbers";
import { MAX_AREA_M2, MIN_AREA_M2, exceedsAreaLimit } from "./shape";

/** 분석 정보를 받지 못했을 때 쓰는 경주시 범위(분석 범위를 바깥으로 넓혀 적은 값) */
export const FALLBACK_STUDY_BOUNDS: Bounds = [128.97, 35.63, 129.56, 36.09];

const MIN_SIDE_M = 1;
const MAX_SIDE_M = 20_000;

export interface CoordinateForm {
  lon: string;
  lat: string;
  width: string;
  height: string;
}

export type CoordinateField = keyof CoordinateForm;
export type CoordinateErrors = Partial<Record<CoordinateField, string>>;

export function emptyCoordinateForm(): CoordinateForm {
  return { lon: "", lat: "", width: "", height: "" };
}

export type ParsedCoordinates =
  | { ok: true; center: LonLat; widthM: number; heightM: number }
  | { ok: false; errors: CoordinateErrors };

/** 범위를 소수 둘째 자리로 적되 좁아지지 않게 바깥으로 맞춘다. */
const lower = (value: number): string => (Math.floor(value * 100 + 1e-6) / 100).toFixed(2);
const upper = (value: number): string => (Math.ceil(value * 100 - 1e-6) / 100).toFixed(2);

export function parseCoordinates(form: CoordinateForm, bounds: Bounds): ParsedCoordinates {
  const messages = zoneMessages.coordinates;
  const [west, south, east, north] = bounds;
  const errors: CoordinateErrors = {};

  const read = (
    field: CoordinateField,
    required: string,
    min: number,
    max: number,
    outOfRange: string,
  ): number => {
    const value = parseNumber(form[field]);
    if (value === null) errors[field] = required;
    else if (value === undefined) errors[field] = messages.notNumber;
    else if (value < min || value > max) errors[field] = outOfRange;
    else return value;
    return Number.NaN;
  };

  const lon = read("lon", messages.lonRequired, west, east, messages.lonRange(lower(west), upper(east)));
  const lat = read("lat", messages.latRequired, south, north, messages.latRange(lower(south), upper(north)));
  const widthM = read("width", messages.widthRequired, MIN_SIDE_M, MAX_SIDE_M, messages.sideRange);
  const heightM = read("height", messages.heightRequired, MIN_SIDE_M, MAX_SIDE_M, messages.sideRange);

  if (!errors.width && !errors.height) {
    const area = widthM * heightM;
    // 화면에서 잰 면적은 좌표가 있어야 잰다. 상한 가까이에서는 가로×세로보다 이 값이 서버와 가깝다.
    const tooWide = !errors.lon && !errors.lat && exceedsAreaLimit(measurePolygon(rectangleAround({ lon, lat }, widthM, heightM)).areaM2);
    if (area < MIN_AREA_M2 || area > MAX_AREA_M2 || tooWide) errors.height = messages.areaRange;
  }

  if (Object.keys(errors).length > 0) return { ok: false, errors };
  return { ok: true, center: { lon, lat }, widthM, heightM };
}

/** 주소를 골라 좌표를 채운 결과. 문장은 담지 않고 그릴 때 만든다. */
export type CoordinateFill =
  | { kind: "point"; label: string }
  | { kind: "estimate"; label: string; meters: number }
  | { kind: "area"; area: string };

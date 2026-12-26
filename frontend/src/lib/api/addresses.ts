/**
 * 주소로 위치 찾기 `GET /api/v1/addresses/search` (docs/API.md 11장, ADR-0013). 분석에는 쓰지 않는다.
 * 적은 글자는 요청의 주소에만 담고, 로그나 오류 문장에는 넣지 않는다.
 */
import { request, type RequestOptions } from "./client";
import type { Bounds } from "./types";
import { fail, flag, list, nullable, num, object, oneOf, sized, text, type Check } from "./validate";

export type AddressOutcome = "found" | "near" | "none";
export type AddressQueryKind = "road" | "lot" | "building";
export type PlaceSource = "official" | "building" | "estimate" | "area";
export type PlaceBasis =
  | "entrance"
  | "shops"
  | "same_number"
  | "road_shape"
  | "neighbours"
  | "lots"
  | "town"
  | "district"
  | "withheld";

export interface AddressQuery {
  kind: AddressQueryKind;
  name: string;
  number: string | null;
}

export interface AddressPlace {
  source: PlaceSource;
  basis: PlaceBasis;
  /** `area`면 null */
  lon: number | null;
  lat: number | null;
  /** 시험에서 열에 아홉 넘게 든 거리. `building` 100, `estimate` 150·300·500, 나머지는 null */
  within_m: number | null;
  bounds: Bounds;
  /** `area`일 때 그 범위의 이름 */
  area_name: string | null;
}

export interface AddressMatch {
  id: string;
  road_address: string;
  lot_address: string;
  /** 대표 지번이 아닌 관련 지번으로 찾았을 때 그 지번 */
  matched_lot: string | null;
  building_name: string | null;
  postal_code: string;
  place: AddressPlace;
}

export interface AddressSearchResponse {
  /** 주소 자료를 만들지 않았으면 false */
  available: boolean;
  outcome: AddressOutcome;
  query: AddressQuery | null;
  total: number;
  matches: readonly AddressMatch[];
  roads: readonly string[];
}

/** 근거와 종류는 정해진 짝이다. */
const BASES: Readonly<Record<PlaceSource, readonly PlaceBasis[]>> = {
  official: ["entrance"],
  building: ["shops"],
  estimate: ["same_number", "road_shape", "neighbours", "lots"],
  area: ["town", "district", "withheld"],
};

const BUILDING_M = 100;
const ESTIMATE_M: readonly number[] = [150, 300, 500];

const whole: Check<number> = (value, path) =>
  typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : fail(path);

const bounds: Check<Bounds> = (value, path) => {
  const [west, south, east, north] = sized(4, num)(value, path);
  return west! <= east! && south! <= north! ? (value as Bounds) : fail(path);
};

const placeShape = object({
  source: oneOf("official", "building", "estimate", "area"),
  basis: oneOf(
    "entrance",
    "shops",
    "same_number",
    "road_shape",
    "neighbours",
    "lots",
    "town",
    "district",
    "withheld",
  ),
  lon: nullable(num),
  lat: nullable(num),
  within_m: nullable(num),
  bounds,
  area_name: nullable(text),
});

/** 종류마다 함께 있어야 하는 값이 다르다. */
const place: Check<AddressPlace> = (value, path) => {
  const item = placeShape(value, path);
  const at = (key: string): string => (path ? `${path}.${key}` : key);

  if (!BASES[item.source].includes(item.basis)) fail(at("basis"));
  const isArea = item.source === "area";
  if ((item.lon === null) !== isArea) fail(at("lon"));
  if ((item.lat === null) !== isArea) fail(at("lat"));
  if (isArea ? !item.area_name : item.area_name !== null) fail(at("area_name"));
  const distanceOk =
    item.source === "estimate"
      ? item.within_m !== null && ESTIMATE_M.includes(item.within_m)
      : item.within_m === (item.source === "building" ? BUILDING_M : null);
  if (!distanceOk) fail(at("within_m"));
  return item as AddressPlace;
};

const match = object({
  id: text,
  road_address: text,
  lot_address: text,
  matched_lot: nullable(text),
  building_name: nullable(text),
  postal_code: text,
  place,
});

const addressQuery = object({ kind: oneOf("road", "lot", "building"), name: text, number: nullable(text) });

const response = object({
  available: flag,
  outcome: oneOf("found", "near", "none"),
  query: nullable(addressQuery),
  total: whole,
  matches: list(match),
  roads: list(text),
});

const checkSearch: Check<AddressSearchResponse> = (value, path) => {
  const answer = response(value, path);
  const at = (key: string): string => (path ? `${path}.${key}` : key);
  // 자료를 만들지 않았으면 답은 "없음"이고 목록이 비어 있다.
  if (!answer.available && (answer.outcome !== "none" || answer.roads.length > 0)) fail(at("outcome"));
  if (answer.outcome === "none" && answer.matches.length > 0) fail(at("matches"));
  return value as AddressSearchResponse;
};

/** 주소를 모르는 서버(404, 화면만 올린 정적 서버)는 자료가 없는 것과 같이 다룬다. */
const NONE: AddressSearchResponse = {
  available: false,
  outcome: "none",
  query: null,
  total: 0,
  matches: [],
  roads: [],
};

/** 한 번에 받는 결과의 수 */
export const SEARCH_LIMIT = 10;

export function searchAddresses(query: string, options?: RequestOptions): Promise<AddressSearchResponse> {
  const params = new URLSearchParams({ q: query, limit: String(SEARCH_LIMIT) });
  return request(
    { url: `/api/v1/addresses/search?${params}`, check: checkSearch, timeoutMs: 20_000, whenMissing: NONE },
    options,
  );
}

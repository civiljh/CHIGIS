/**
 * 주소 자료의 요약 `GET /api/v1/addresses` (docs/API.md 11장). 만들지 않았거나 이 기능이 없는 서버는 "없음"이다.
 * 위치를 찾을 때만 쓰는 자료이며 위험도 계산에는 쓰지 않는다.
 */
import { request, type RequestOptions } from "./client";
import { dateText, fail, flag, list, nullable, num, object, oneOf, sized, text, type Check } from "./validate";

export type AddressPlaceSource = "official" | "building" | "estimate" | "area";

/** 자리를 어떤 근거로 알았는지. 거리를 밝히지 않는 근거(`official`, `area`)는 `within_m`이 `null` */
export interface AddressPlaceShare {
  source: AddressPlaceSource;
  within_m: number | null;
  count: number;
  percent: number;
}

/** 아는 주소를 숨기고 다시 찾은 시험에서 `within_m` 안에 든 비율 */
export interface HiddenBand {
  within_m: number;
  count: number;
  /** 시험에 든 수(`count`)가 0이면 `null`(0%라고 하면 거짓이 된다) */
  inside_percent: number | null;
}

/** 따로 만든 자료(OSM 번지)와 견준 결과 */
export interface IndependentGroup {
  source: AddressPlaceSource;
  within_m: number;
  count: number;
  inside_count: number;
  /** `count`가 0이면 `null` */
  median_m: number | null;
}

export interface OfficialFile {
  matched: number;
  withheld: number;
  unmatched: number;
  sha256: string;
}

export interface AddressDataSource {
  dataset_id: string;
  title: string;
  source_org: string;
  license: string;
  /** 기준일. 자료마다 적은 모양이 달라 그대로 둔다(예: "2026년 11월 자료") */
  valid_time: string | null;
  attribution: readonly string[];
}

export interface AddressSummary {
  schema_version: 1;
  created_at: string;
  address_count: number;
  /** `official`부터 `area`까지 여섯 줄 */
  places: readonly AddressPlaceShare[];
  checks: {
    hidden: { trials: number; bands: readonly HiddenBand[] };
    independent: { count: number; groups: readonly IndependentGroup[] };
  };
  official: OfficialFile | null;
  sources: readonly AddressDataSource[];
  /** 화면에 그대로 보일 한계 */
  notes: readonly string[];
}

export interface AddressSummaryResponse {
  available: boolean;
  result: AddressSummary | null;
}

const source = oneOf("official", "building", "estimate", "area");

const version: Check<1> = (value, path) => (value === 1 ? 1 : fail(path));

const place = object({ source, within_m: nullable(num), count: num, percent: num });
const band = object({ within_m: num, count: num, inside_percent: nullable(num) });
const group = object({ source, within_m: num, count: num, inside_count: num, median_m: nullable(num) });
const dataSource = object({
  dataset_id: text,
  title: text,
  source_org: text,
  license: text,
  valid_time: nullable(text),
  attribution: list(text),
});

const summary = object({
  schema_version: version,
  created_at: dateText,
  address_count: num,
  places: sized(6, place),
  checks: object({
    hidden: object({ trials: num, bands: list(band) }),
    independent: object({ count: num, groups: list(group) }),
  }),
  official: nullable(object({ matched: num, withheld: num, unmatched: num, sha256: text })),
  sources: list(dataSource),
  notes: list(text),
});

const response = object({ available: flag, result: nullable(summary) });

const checkAddressSummary: Check<AddressSummaryResponse> = (value, path) => {
  const { available, result } = response(value, path);
  // `available`과 `result`는 함께 있거나 함께 없다.
  if (available !== (result !== null)) fail(path ? `${path}.result` : "result");
  return value as AddressSummaryResponse;
};

const NONE: AddressSummaryResponse = { available: false, result: null };

export function getAddressSummary(options?: RequestOptions): Promise<AddressSummaryResponse> {
  return request(
    { url: "/api/v1/addresses", check: checkAddressSummary, timeoutMs: 20_000, whenMissing: NONE },
    options,
  );
}

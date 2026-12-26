/**
 * 시험에서만 쓰는 주소 자료 요약. 실제 값이 아니며, 화면이 숫자와 문장을 응답에서 읽는지
 * 보이도록 일부러 실제와 다른 값을 쓴다. 0인 줄과 수가 적은 줄이 하나씩 있다.
 */
import type { AddressSummary } from "@/lib/api/address-summary";

export function makeAddressSummary(overrides: Partial<AddressSummary> = {}): AddressSummary {
  return {
    schema_version: 1,
    created_at: "2026-01-02",
    address_count: 1000,
    places: [
      { source: "official", within_m: null, count: 0, percent: 0 },
      { source: "building", within_m: 100, count: 140, percent: 14 },
      { source: "estimate", within_m: 150, count: 300, percent: 30 },
      { source: "estimate", within_m: 300, count: 250, percent: 25 },
      { source: "estimate", within_m: 500, count: 110, percent: 11 },
      { source: "area", within_m: null, count: 200, percent: 20 },
    ],
    checks: {
      hidden: {
        trials: 500,
        bands: [
          { within_m: 150, count: 300, inside_percent: 97 },
          { within_m: 300, count: 180, inside_percent: 96 },
          { within_m: 500, count: 20, inside_percent: 95 },
        ],
      },
      independent: {
        count: 130,
        groups: [
          { source: "building", within_m: 100, count: 60, inside_count: 54, median_m: 12 },
          { source: "estimate", within_m: 150, count: 51, inside_count: 47, median_m: 40 },
          { source: "estimate", within_m: 300, count: 15, inside_count: 12, median_m: 120 },
          { source: "estimate", within_m: 500, count: 4, inside_count: 3, median_m: 210 },
        ],
      },
    },
    official: null,
    sources: [
      {
        dataset_id: "test_addresses",
        title: "시험용 주소 자료",
        source_org: "시험 기관",
        license: "시험용 이용 조건",
        valid_time: "2026년 1월 자료",
        attribution: ["시험용 주소 출처 표기"],
      },
      {
        dataset_id: "test_roads",
        title: "시험용 도로 자료",
        source_org: "시험 기여자",
        license: "시험용 이용 조건",
        valid_time: null,
        attribution: ["© 시험 첫 줄", "시험 둘째 줄"],
      },
    ],
    notes: ["시험용 주소 한계 하나.", "시험용 주소 한계 둘."],
    ...overrides,
  };
}

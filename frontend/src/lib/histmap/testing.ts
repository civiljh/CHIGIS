/**
 * 시험에서만 쓰는 과거 지도 응답. 실제 값이 아니며, 화면이 숫자와 문장을 응답에서 읽는지
 * 보이도록 일부러 실제와 다른 값을 쓴다.
 */
import type { HistoryMap } from "@/lib/api";

export function makeHistoryMap(overrides: Partial<HistoryMap> = {}): HistoryMap {
  return {
    title: "1:25,000 시험 지형도 (1900년 측도, 1901–1903년 수정)",
    tiles: {
      url: "/tiles/history.pmtiles?v=0123456789ab",
      min_zoom: 9,
      max_zoom: 14,
      tile_size: 512,
      bounds: [129.0, 35.67, 129.51, 36.0],
    },
    sheets: [
      { id: "aa000aa0001", name: "試驗甲", name_ko: "시험갑", surveyed: 1900, revised: 1903, source_url: "https://purl.example.test/a" },
      { id: "bb000bb0002", name: "試驗乙", name_ko: "시험을", surveyed: 1900, revised: 1901, source_url: "https://purl.example.test/b" },
    ],
    position_check: { points: 7, median_m: 45, max_m: 1200 },
    land_covered_percent: 55.5,
    attribution: ["시험 도서관 <원자료>"],
    license: "시험용 이용 조건",
    retrieved_at: "2026-01-02T03:04:05Z",
    notes: ["시험용 설명 하나.", "시험용 설명 둘."],
    ...overrides,
  };
}

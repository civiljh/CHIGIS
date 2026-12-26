/**
 * 시험용 위성 임베딩 비교 결과. 수는 모두 지어낸 것이며 실제 결과와 다르다(화면이 응답에서 읽는지 보려고).
 * 시험 파일과 E2E에서만 가져다 쓴다(Playwright가 읽으므로 `@/`는 형식만 가져온다).
 * 글은 서버처럼 요청한 언어로 만든다.
 */
import type {
  EmbeddingByBuffer,
  EmbeddingCaptured,
  EmbeddingCapturedByModel,
  EmbeddingDifference,
  EmbeddingResult,
} from "@/lib/api/embedding";

export type TestLanguage = "ko" | "en";

const TEXT = {
  ko: {
    names: { current: "지금 방식(구간별 비율)", ring: "둘레 값", own: "자기 칸 값(참고)" },
    descriptions: {
      current: "시험용 지금 방식 설명입니다.",
      ring: "시험용 둘레 값 설명입니다.",
      own: "시험용 자기 칸 값 설명입니다.",
    },
    rule: "시험용 채택 기준 문장입니다.",
    reasons: ["시험용 판정 이유 문장 하나입니다.", "시험용 판정 이유 문장 둘입니다."],
    notApplied: "시험용 참고 까닭 문장입니다.",
    findings: ["시험용 결과 문장 하나입니다.", "시험용 결과 문장 둘입니다."],
    caveats: ["시험용 주의 문장입니다."],
    title: "시험용 위성 임베딩",
  },
  en: {
    names: { current: "Current method (ratios by bin)", ring: "Ring values", own: "Own-cell values (for reference)" },
    descriptions: {
      current: "Sample description of the current method.",
      ring: "Sample description of the ring values.",
      own: "Sample description of the own-cell values.",
    },
    rule: "Sample adoption rule sentence.",
    reasons: ["Sample verdict reason one.", "Sample verdict reason two."],
    notApplied: "Sample reference reason sentence.",
    findings: ["Sample finding one.", "Sample finding two."],
    caveats: ["Sample caveat."],
    title: "Sample satellite embedding",
  },
} as const;

/** 상위 5·15·35·65% 면적의 [비율, 아래 끝, 위 끝] */
type Shares = readonly [Quad, Quad, Quad, Quad];
type Quad = readonly [number, number, number];
const AREAS = [5, 15, 35, 65] as const;

const captured = (rows: Shares): EmbeddingCaptured[] =>
  rows.map(([site_percent, low, high], index) => ({ area_percent: AREAS[index]!, site_percent, low, high }));

const differences = (rows: Shares): EmbeddingDifference[] =>
  rows.map(([difference, low, high], index) => ({ area_percent: AREAS[index]!, difference, low, high }));

const byModel = (current: Shares, ring: Shares, own: Shares): EmbeddingCapturedByModel => ({
  current: captured(current),
  ring: captured(ring),
  own: captured(own),
});

/** 1km 완충: 15%의 둘레 값 차이는 0을 벗어나고 65%의 차이는 0을 포함한다. */
const AT_1KM: EmbeddingByBuffer = {
  buffer_m: 1000,
  full: byModel(
    [[11.1, 6.1, 16.1], [41.1, 30.1, 52.1], [61.1, 50.1, 72.1], [81.1, 70.1, 91.1]],
    [[12.2, 7.2, 17.2], [52.2, 40.2, 64.2], [62.2, 51.2, 73.2], [82.3, 71.3, 92.3]],
    [[13.3, 8.3, 18.3], [55.5, 44.5, 66.5], [63.3, 52.3, 74.3], [84.4, 73.4, 94.4]],
  ),
  environment_only: byModel(
    [[1.5, 0.5, 2.5], [21.1, 15.1, 27.1], [51.1, 41.1, 61.1], [71.1, 61.1, 81.1]],
    [[2.5, 1.5, 3.5], [44.4, 34.4, 54.4], [52.2, 42.2, 62.2], [72.2, 62.2, 82.2]],
    [[3.5, 2.5, 4.5], [46.6, 36.6, 56.6], [53.3, 43.3, 63.3], [75.5, 65.5, 85.5]],
  ),
  differences: {
    full: {
      ring: differences([[1.1, 0.1, 2.1], [11.1, 2.1, 20.1], [1.3, -0.7, 3.3], [1.2, -0.8, 3.2]]),
      own: differences([[2.2, 0.2, 4.2], [14.4, 5.4, 23.4], [2.3, 0.3, 4.3], [3.3, 0.3, 6.3]]),
    },
    environment_only: {
      ring: differences([[1.0, 0.5, 1.5], [23.3, 13.3, 33.3], [1.1, -0.9, 3.1], [-1.1, -5.1, 2.9]]),
      own: differences([[2.0, 0.5, 3.5], [25.5, 15.5, 35.5], [2.1, 0.1, 4.1], [4.4, -2.4, 11.4]]),
    },
  },
};

/** 화면에 나오면 안 되는 0m 완충의 수 */
const AT_0M: EmbeddingByBuffer = {
  buffer_m: 0,
  full: byModel(
    [[99.1, 99.1, 99.1], [99.2, 99.2, 99.2], [99.3, 99.3, 99.3], [99.4, 99.4, 99.4]],
    [[99.5, 99.5, 99.5], [99.6, 99.6, 99.6], [99.7, 99.7, 99.7], [99.8, 99.8, 99.8]],
    [[99.9, 99.9, 99.9], [99.9, 99.9, 99.9], [99.9, 99.9, 99.9], [99.9, 99.9, 99.9]],
  ),
  environment_only: byModel(
    [[98.1, 98.1, 98.1], [98.2, 98.2, 98.2], [98.3, 98.3, 98.3], [98.4, 98.4, 98.4]],
    [[98.5, 98.5, 98.5], [98.6, 98.6, 98.6], [98.7, 98.7, 98.7], [98.8, 98.8, 98.8]],
    [[98.9, 98.9, 98.9], [98.9, 98.9, 98.9], [98.9, 98.9, 98.9], [98.9, 98.9, 98.9]],
  ),
  differences: {
    full: {
      ring: differences([[9.1, 9.1, 9.1], [9.2, 9.2, 9.2], [9.3, 9.3, 9.3], [9.4, 9.4, 9.4]]),
      own: differences([[9.5, 9.5, 9.5], [9.6, 9.6, 9.6], [9.7, 9.7, 9.7], [9.8, 9.8, 9.8]]),
    },
    environment_only: {
      ring: differences([[8.1, 8.1, 8.1], [8.2, 8.2, 8.2], [8.3, 8.3, 8.3], [8.4, 8.4, 8.4]]),
      own: differences([[8.5, 8.5, 8.5], [8.6, 8.6, 8.6], [8.7, 8.7, 8.7], [8.8, 8.8, 8.8]]),
    },
  },
};

export function makeEmbeddingResult(
  overrides: Partial<EmbeddingResult> = {},
  language: TestLanguage = "ko",
): EmbeddingResult {
  const text = TEXT[language];
  return {
    schema_version: 1,
    created_at: "2026-01-02",
    analysis_id: "R0-000000test",
    model_version: "test-model",
    site_count: 100,
    block_count: 10,
    block_size_m: 5000,
    interval_percent: 90,
    bootstrap_runs: 100,
    seed: 1,
    package_versions: { numpy: "0.0.0" },
    source: {
      dataset_id: "test_embedding",
      title: text.title,
      year: 2020,
      license: "TEST-1.0",
      attribution: ["Sample attribution line."],
      source_url: "https://example.org/sample-embedding",
      resolution_m: 10,
      dimensions: 8,
      file_sha256: "0".repeat(64),
    },
    features: {
      cells: 1000,
      ring_inner_m: 150,
      ring_outer_m: 500,
      zone_share_limit_percent: 90,
      zone_not_excluded_cells: 1,
      ring_valid_pixels_min: 1,
      ring_valid_pixels_median: 2.5,
      zone_pixel_percent: 1.5,
    },
    models: [
      { key: "current", name: text.names.current, description: text.descriptions.current, judged: false, settings: {} },
      { key: "ring", name: text.names.ring, description: text.descriptions.ring, judged: true, settings: { alpha: 1 } },
      { key: "own", name: text.names.own, description: text.descriptions.own, judged: false, settings: { alpha: 1 } },
    ],
    by_buffer: [AT_0M, AT_1KM],
    adoption: {
      rule: text.rule,
      models: [{ key: "ring", met: false, reasons: [...text.reasons] }],
      not_applied: [{ key: "own", reason: text.notApplied }],
    },
    findings: [...text.findings],
    caveats: [...text.caveats],
    ...overrides,
  };
}

/**
 * 시험용 분석 자료. 실제 분석 결과가 아니며(`data_status: "simulated"`), 유산 이름·좌표·수치는 모두 지어낸 것이다.
 * 시험 파일에서만 가져다 쓴다. 부를 때마다 새 객체를 만든다. `overrides`는 맨 위 항목을 통째로 바꾼다.
 */
import type {
  AlternativeAnalysis,
  AnalysisInfo,
  Captured,
  CellDetail,
  ClassShare,
  Dataset,
  Level,
  LevelClass,
  Meta,
  ModelComparison,
  ModelDifference,
  QualityCheck,
  ZoneAnalysis,
  ZonePart,
} from "@/lib/api";

const LABELS = ["매우 낮음", "낮음", "보통", "높음", "매우 높음"] as const;
const LEVELS = [1, 2, 3, 4, 5] as const satisfies readonly Level[];

function analysisInfo(): AnalysisInfo {
  return {
    analysis_id: "R1-0000000000",
    created_at: "2026-12-20T03:00:00Z",
    model_version: "risk-1.0",
    feature_set_version: "features-1.0",
    data_status: "simulated",
  };
}

function classes(bounds: readonly [number, number, number, number]): LevelClass[] {
  const edges = [0, ...bounds, 100];
  return LEVELS.map((level, index) => ({
    level,
    label: LABELS[index] ?? "",
    min: edges[index] ?? 0,
    max: edges[index + 1] ?? 100,
  }));
}

/** 상위 5·15·35·65% 면적. `random`은 90% 범위가 없다. */
function captured(sites: readonly [number, number, number, number], withRange = true): Captured[] {
  return [5, 15, 35, 65].map((area_percent, index) => {
    const site_percent = sites[index] ?? 0;
    return {
      area_percent,
      site_percent,
      low: withRange ? Math.max(0, site_percent - 10) : null,
      high: withRange ? Math.min(100, site_percent + 10) : null,
    };
  });
}

/** 상위 5·15·35·65% 면적의 차이. 순서대로 [차이, low, high] */
function differences(rows: readonly (readonly [number, number, number])[]): ModelDifference[] {
  return rows.map(([difference, low, high], index) => ({
    area_percent: [5, 15, 35, 65][index] ?? 0,
    difference,
    low,
    high,
  }));
}

/**
 * 모델 비교의 시험값. 실제 비교 결과가 아니라 알아보기 쉬운 어림수로 지어낸 것이다.
 * 1km 완충의 상위 15%·65%에서 차이의 범위가 0에 걸치는 경우, 끝이 0인 경우, 음수뿐인 경우, 양수뿐인 경우가 있다.
 */
function modelComparison(): ModelComparison {
  const atOneKm = {
    full: {
      current: captured([20, 40, 60, 80]),
      random_forest: captured([21, 41, 61, 81]),
      xgboost: captured([10, 30, 50, 70]),
      ensemble: captured([22, 52, 62, 80]),
    },
    environment_only: {
      current: captured([5, 15, 25, 35]),
      random_forest: captured([6, 16, 26, 36]),
      xgboost: captured([4, 14, 24, 34]),
      ensemble: captured([7, 17, 27, 37]),
    },
    differences: {
      full: {
        random_forest: differences([[1, -1, 3], [1, -2, 4], [1, -1, 3], [1, 0, 2]]),
        xgboost: differences([[-10, -15, -5], [-10, -20, -5], [-10, -15, -5], [-10, -15, -5]]),
        ensemble: differences([[2, 1, 3], [12, 10, 20], [2, 1, 3], [0, -1, 1]]),
      },
      environment_only: {
        random_forest: differences([[1, -1, 3], [1, -1, 3], [1, -1, 3], [1, -1, 3]]),
        xgboost: differences([[-1, -3, 1], [-1, -3, 1], [-1, -3, 1], [-1, -3, 1]]),
        ensemble: differences([[2, -2, 6], [2, -2, 6], [2, -2, 6], [2, -2, 6]]),
      },
    },
  };
  // 거리를 빼지 않은 결과. 화면에 보이면 안 되는 값이라 1km와 다르게 둔다.
  const sameAsCurrent = () => differences([[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]]);
  const near = () => captured([60, 70, 80, 90]);
  const noBuffer = () => ({ current: near(), random_forest: near(), xgboost: near(), ensemble: near() });
  const noDifference = () => ({ random_forest: sameAsCurrent(), xgboost: sameAsCurrent(), ensemble: sameAsCurrent() });

  return {
    analysis_id: analysisInfo().analysis_id,
    created_at: "2026-12-20",
    site_count: 138,
    block_count: 10,
    interval_percent: 90,
    bootstrap_runs: 100,
    seed: 1,
    // 설정은 화면에서 읽지 않는다. 형식 시험이 모든 항목을 훑으므로 비워 둔다.
    models: [
      { key: "current", name: "지금 방식(구간별 비율)", settings: {} },
      { key: "random_forest", name: "랜덤 포레스트", settings: {} },
      { key: "xgboost", name: "XGBoost", settings: {} },
      { key: "ensemble", name: "두 모델의 평균", settings: {} },
    ],
    by_buffer: [
      {
        buffer_m: 0,
        full: noBuffer(),
        environment_only: noBuffer(),
        differences: { full: noDifference(), environment_only: noDifference() },
      },
      { buffer_m: 1000, ...atOneKm },
    ],
    adoption: {
      rule: "시험용 채택 기준 문장입니다.",
      models: (["random_forest", "xgboost", "ensemble"] as const).map((key) => ({
        key,
        met: false,
        reasons: ["시험용 채택 이유 문장입니다."],
      })),
    },
    findings: ["시험용 비교 해석 문장입니다."],
    caveats: ["시험용 비교 주의 문장입니다."],
  };
}

export function makeMeta(overrides: Partial<Meta> = {}): Meta {
  const full = () => captured([30, 50, 70, 90]);
  const proximityOnly = () => captured([28, 46, 66, 88]);
  const environmentOnly = () => captured([12, 30, 55, 80]);
  const results = () => ({ full: full(), proximity_only: proximityOnly(), environment_only: environmentOnly() });

  return {
    analysis: analysisInfo(),
    study_area: { name: "경주시", bounds: [128.97, 35.63, 129.56, 36.08], land_area_m2: 10_000_000 },
    grid: { cell_size_m: 100, crs: "EPSG:5179", cell_count: 1000 },
    layers: {
      grid: { url: "/tiles/grid.pmtiles?v=000000000000", min_zoom: 8, max_zoom: 13 },
      boundary: { url: "/tiles/boundary.geojson?v=000000000000" },
      excluded: { url: "/tiles/excluded.geojson?v=000000000000" },
      waterways: { url: "/tiles/waterways.geojson?v=000000000000" },
      heritage: { url: "/tiles/heritage.geojson?v=000000000000" },
      heritage_points: { url: "/tiles/heritage_points.geojson?v=000000000000" },
    },
    metrics: [
      { key: "risk", name: "종합 위험도", description: "시험용 위험도 설명", classes: classes([35, 65, 85, 95]) },
      { key: "confidence", name: "데이터 신뢰도", description: "시험용 신뢰도 설명", classes: classes([20, 40, 60, 80]) },
      { key: "uncertainty", name: "예측 불확실성", description: "시험용 불확실성 설명", classes: classes([5, 10, 20, 30]) },
    ],
    heritage_types: [
      { key: "tomb", name: "고분·묘", site_count: 40, weight: 0.2, components: ["environment", "proximity"], small_sample: false },
      { key: "buddhist", name: "불교유산", site_count: 60, weight: 0.4, components: ["environment", "proximity"], small_sample: false },
      { key: "fortress", name: "성곽·관아", site_count: 8, weight: 0.1, components: ["proximity"], small_sample: true },
      { key: "living", name: "생활·생산·기타", site_count: 30, weight: 0.3, components: ["environment", "proximity", "rule"], small_sample: false },
    ],
    validation: {
      method: "시험용 검증 방법",
      site_count: 138,
      block_count: 10,
      buffer_m: 1000,
      interval_percent: 90,
      captured: full(),
      comparisons: [
        { key: "random", name: "무작위", captured: captured([5, 15, 35, 65], false) },
        { key: "proximity_only", name: "근접도만 쓴 경우", captured: proximityOnly() },
        { key: "environment_only", name: "환경 유사도만 쓴 경우", captured: environmentOnly() },
        { key: "without_rule", name: "입지 규칙을 뺀 경우", captured: full() },
      ],
      by_distance: [0, 1000, 2000, 3000, 5000].map((buffer_m) => ({ buffer_m, ...results() })),
      by_year: [1975, 1985, 1995, 2005].map((known_until, index) => ({
        known_until,
        known_count: 60 + index * 20,
        later: { site_count: 78 - index * 20, ...results() },
        later_apart: { min_distance_m: 1000, site_count: 30 - index * 5, ...results() },
      })),
      findings: ["시험용 해석 문장입니다."],
      caveats: ["시험용 주의 문장입니다."],
    },
    limitations: ["시험용 한계 문장입니다."],
    sources: [
      { dataset_id: "test_dem", title: "시험용 표고", attribution: ["시험용 출처 표기"], retrieved_at: "2026-12-20T07:00:00Z" },
      { dataset_id: "test_other", title: "시험용 자료", attribution: [], retrieved_at: null },
    ],
    missing_inputs: [
      { key: "geology", name: "지질", reason: "시험용 지질 자료가 없는 이유입니다." },
      { key: "soil", name: "토양", reason: "시험용 토양 자료가 없는 이유입니다." },
    ],
    model_comparison: modelComparison(),
    ...overrides,
  };
}

export function makeCell(overrides: Partial<CellDetail> = {}): CellDetail {
  const environment = () => ({
    key: "environment" as const,
    name: "환경 유사도",
    score: 78.1,
    factors: [
      { feature: "elevation_m", name: "표고", value: 43.9, unit: "m", range_min: null, range_max: 50, site_percent: 31, area_percent: 12.4 },
      { feature: "slope_deg", name: "경사", value: 4.2, unit: "°", range_min: 3, range_max: 6, site_percent: 25.5, area_percent: 14 },
      { feature: "relief_500m", name: "주변 저지대와의 높이 차", value: 180, unit: "m", range_min: 150, range_max: null, site_percent: 4, area_percent: 6.5 },
      { feature: "dist_water_m", name: "하천 거리", value: 120.5, unit: "m", range_min: 100, range_max: 200, site_percent: 18.4, area_percent: 8.8 },
    ],
  });
  const proximity = () => ({ key: "proximity" as const, name: "근접도", score: 99, nearest_site_m: 120, decay_m: 2000 });
  const rule = () => ({
    key: "rule" as const,
    name: "입지 규칙",
    score: 88,
    grades: [
      { feature: "elevation_m", name: "표고", value: 43.9, unit: "m", grade: 4 as const },
      { feature: "slope_deg", name: "경사", value: 4.2, unit: "°", grade: 4 as const },
      { feature: "dist_water_m", name: "하천 거리", value: 120.5, unit: "m", grade: 4 as const },
    ],
    source: { title: "시험용 입지 규칙 출처", url: "https://example.org/rule" },
  });
  const heritage = {
    code: "00000000000000001",
    name: "시험용 유산 1",
    designation: "사적",
    zone: "designated" as const,
    type: "tomb" as const,
    era: "신라",
  };

  return {
    cell_id: "100m_E1000000_N1700000",
    analysis: analysisInfo(),
    center: { lon: 129.3, lat: 35.9 },
    polygon: {
      type: "Polygon",
      coordinates: [[[129.2995, 35.8995], [129.3005, 35.8995], [129.3005, 35.9005], [129.2995, 35.9005], [129.2995, 35.8995]]],
    },
    risk: { score: 87.2, level: 4, label: "높음", dominant_type: "living" },
    environment: { score: 71.3, level: 3, label: "보통" },
    confidence: {
      score: 66.4,
      level: 4,
      label: "높음",
      deductions: [
        { key: "survey_history", label: "지표·발굴조사 이력 자료가 없다", points: 15, scope: "city" },
        { key: "geology", label: "지질·토양 자료가 없다", points: 10, scope: "city" },
        { key: "history_map", label: "과거 지도와 옛길 자료가 없다", points: 5, scope: "city" },
        { key: "tree", label: "표고 자료가 나무 높이를 포함한다", points: 0.6, scope: "cell" },
        { key: "built", label: "표고 자료가 건물 높이를 포함하고 지형이 바뀌었을 수 있다", points: 3, scope: "cell" },
        { key: "distance", label: "가까운 곳에 비교할 유산이 적다", points: 0, scope: "cell" },
      ],
    },
    uncertainty: { score: 12.3, level: 3, label: "보통" },
    types: [
      { key: "living", name: "생활·생산·기타", score: 91, level: 4, label: "높음", site_count: 30, small_sample: false, components: [environment(), proximity(), rule()] },
      { key: "buddhist", name: "불교유산", score: 72.4, level: 3, label: "보통", site_count: 60, small_sample: false, components: [environment(), proximity()] },
      { key: "fortress", name: "성곽·관아", score: 50, level: 2, label: "낮음", site_count: 8, small_sample: true, components: [proximity()] },
      { key: "tomb", name: "고분·묘", score: 20.5, level: 1, label: "매우 낮음", site_count: 40, small_sample: false, components: [environment(), proximity()] },
    ],
    terrain: [
      { key: "elevation_m", name: "표고", value: 43.9, unit: "m", source_id: "test_dem" },
      { key: "slope_deg", name: "경사", value: 4.2, unit: "°", source_id: "test_dem" },
      { key: "relief_500m", name: "주변 저지대와의 높이 차", value: 180, unit: "m", source_id: "test_dem" },
      { key: "dist_water_m", name: "하천 거리", value: 120.5, unit: "m", source_id: "test_other" },
    ],
    missing_inputs: [
      { key: "geology", name: "지질" },
      { key: "soil", name: "토양" },
    ],
    heritage: { overlaps: [{ ...heritage }], nearest: { ...heritage, distance_m: 0 } },
    warnings: [],
    limitations: ["시험용 한계 문장입니다."],
    source_ids: ["test_dem", "test_other"],
    ...overrides,
  };
}

/** 등급별 면적(㎡) 다섯 개. 비율은 소수 첫째 자리이며, 다섯 값의 합이 정확히 100.0이 되는 면적만 쓴다. */
function shares(areas: readonly [number, number, number, number, number]): ClassShare[] {
  const total = areas.reduce((sum, area) => sum + area, 0);
  const percents = areas.map((area) => Math.round((area / total) * 1000) / 10);
  return LEVELS.map((level, index) => ({
    level,
    label: LABELS[index] ?? "",
    area_m2: areas[index] ?? 0,
    percent: percents[index] ?? 0,
  }));
}

function zonePart(scale: number): ZonePart {
  const areas = (values: readonly [number, number, number, number, number]) =>
    shares([values[0] * scale, values[1] * scale, values[2] * scale, values[3] * scale, values[4] * scale]);
  const typeSummary = (key: "tomb" | "buddhist" | "fortress" | "living", name: string, mean: number, max: number) => ({
    key,
    name,
    mean,
    max,
    classes: areas([10_000, 20_000, 15_000, 6_000, 0]),
  });

  return {
    area_m2: 51_000 * scale,
    risk: { mean: 71.2, max: 93.4, max_cell_id: "100m_E1000000_N1700000", classes: areas([0, 10_000, 20_000, 15_000, 6_000]) },
    environment: { mean: 62, max: 88.1, classes: areas([5_000, 12_000, 20_000, 14_000, 0]) },
    types: [
      typeSummary("tomb", "고분·묘", 45.2, 80.1),
      typeSummary("buddhist", "불교유산", 65, 90.1),
      typeSummary("fortress", "성곽·관아", 30.5, 61),
      typeSummary("living", "생활·생산·기타", 70.4, 91),
    ],
    confidence: { mean: 58, min: 51, classes: areas([0, 0, 40_000, 11_000, 0]) },
    uncertainty: { mean: 14, max: 22, classes: areas([0, 6_000, 40_000, 5_000, 0]) },
  };
}

export function makeZoneAnalysis(overrides: Partial<ZoneAnalysis> = {}): ZoneAnalysis {
  const overlap = {
    code: "00000000000000001",
    name: "시험용 유산 1",
    designation: "사적",
    zone: "designated" as const,
    type: "tomb" as const,
    era: "신라",
  };
  const nearby = {
    code: "00000000000000002",
    name: "시험용 유산 2",
    designation: "보물",
    zone: "protection" as const,
    type: "buddhist" as const,
    era: "통일신라",
  };
  const law = () => [{ title: "시험용 법령 조항", url: "https://example.org/law" }];

  return {
    analysis: analysisInfo(),
    analyzed_at: "2026-12-26T03:00:00Z",
    zone: {
      name: "시험 구역 1",
      area_m2: 52_340.5,
      perimeter_m: 980.2,
      center: { lon: 129.301, lat: 35.901 },
      bounds: [129.3, 35.9, 129.303, 35.902],
      analyzed_area_m2: 51_000,
      excluded_area_m2: 1_340.5,
      outside_area_m2: 0,
      cell_count: 9,
    },
    inside: zonePart(1),
    surroundings: { buffer_m: 500, ...zonePart(20) },
    heritage: {
      overlaps: [{ ...overlap, overlap_area_m2: 120 }],
      nearby: [{ ...nearby, distance_m: 230 }],
      nearest: { ...overlap, distance_m: 0 },
    },
    terrain: [
      { key: "elevation_m", name: "표고", unit: "m", mean: 44.1, min: 41, max: 47.5 },
      { key: "slope_deg", name: "경사", unit: "°", mean: 4.3, min: 1.2, max: 9.8 },
      { key: "dist_water_m", name: "가장 가까운 하천까지 거리", unit: "m", mean: 210.4, min: 120, max: 320.6 },
    ],
    impact: {
      conditions: {
        development_type: "housing",
        building_area_m2: 12_000,
        infrastructure_area_m2: 3_000,
        floors_above: 15,
        floors_below: 2,
        excavation_depth_m: 8,
      },
      excavation_area_m2: 15_000,
      excavation_area_assumed: false,
      excavation_volume_m3: 120_000,
      high_risk_area_m2: 21_000,
      excavation_in_high_risk_m2: { min: 0, max: 15_000 },
      avoidable_by_layout: true,
    },
    checks: [
      { key: "area_threshold", status: "may_apply", title: "시험용 확인 사항 1", detail: "시험용 설명입니다.", laws: law() },
      { key: "designated_overlap", status: "may_apply", title: "시험용 확인 사항 2", detail: "시험용 설명입니다.", laws: law() },
      { key: "preservation_area", status: "not_indicated", title: "시험용 확인 사항 3", detail: "시험용 설명입니다.", laws: law() },
      { key: "buried_heritage_area", status: "unknown", title: "시험용 확인 사항 4", detail: "시험용 설명입니다.", laws: law() },
    ],
    recommendation: { key: "consult_first", text: "시험용 권고 문장입니다.", notes: ["시험용 권고 설명입니다."] },
    warnings: [{ code: "zone_partly_water", message: "구역에 분석하지 않은 수면이 1,340㎡ 있습니다." }],
    limitations: ["시험용 한계 문장입니다."],
    law_checked_on: "2026-12-20",
    source_ids: ["test_dem", "test_other"],
    ...overrides,
  };
}

/**
 * 개발 대안 분석의 시험값. 의견, 확인할 사항의 제목, 유형 이름, 주의 문장은 서버(`zone.texts`,
 * `alternatives.texts`와 영어판)의 글자 그대로다. 화면 사전이 서버의 글과 같은지 이 값으로 지킨다.
 * 주의 문장의 수는 수면 1,340.5㎡, 범위 밖 2,500.7㎡(12.3%), 겹침 2,000.9㎡로 만든 것이다. 수치는 지어낸 것이다.
 */
export const ALTERNATIVE_SERVER_TEXTS = {
  ko: {
    opinions: {
      consult_first: "계획을 확정하기 전에 관할 기관과 먼저 협의하는 것이 좋겠습니다.",
      onsite_review_first: "계획 단계에서 전문가의 현장 확인을 우선 검토하세요.",
      onsite_review_with_layout: "배치를 검토할 때 현장 확인을 함께 검토하세요.",
      no_strong_signal: "지금 자료에서 두드러진 신호는 없습니다. 유산이 없다는 뜻은 아닙니다.",
    },
    checks: {
      area_threshold: "영향진단 대상 면적 기준",
      designated_overlap: "지정·보호구역과 겹침",
      preservation_area: "역사문화환경 보존지역",
      buried_heritage_area: "매장유산 유존지역·고시 구역",
    },
    types: { tomb: "고분·묘", buddhist: "불교유산", fortress: "성곽·관아", living: "생활·생산·기타" },
    single: {
      smaller:
        "구역이 격자 한 칸(1만㎡)보다 작아 결과가 대략적입니다. 격자 크기는 계산 단위이며 위치 정확도를 뜻하지 않습니다.",
      water:
        "구역에 분석하지 않은 수면이 1,340㎡ 있습니다. 이 면적은 분석에서 빠졌으며, 수면이라 분석하지 않았다는 뜻일 뿐 유산이 없다는 뜻이 아닙니다.",
      outside: "구역의 2,500㎡(12.3%)가 분석 범위(경주시) 밖에 있어 안쪽만 분석했습니다.",
      almostOutside: "구역의 2,500㎡(99.9% 초과)가 분석 범위(경주시) 밖에 있어 안쪽만 분석했습니다.",
      far: "구역에서 3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 이런 곳에서는 낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 확인하세요.",
    },
    several: {
      smaller:
        "대안의 구역을 합친 면적이 격자 한 칸(1만㎡)보다 작아 결과가 대략적입니다. 격자 크기는 계산 단위이며 위치 정확도를 뜻하지 않습니다.",
      water:
        "대안의 구역에 분석하지 않은 수면이 1,340㎡ 있습니다. 이 면적은 분석에서 빠졌으며, 수면이라 분석하지 않았다는 뜻일 뿐 유산이 없다는 뜻이 아닙니다.",
      outside: "대안의 구역 가운데 2,500㎡(12.3%)가 분석 범위(경주시) 밖에 있어 안쪽만 분석했습니다.",
      almostOutside: "대안의 구역 가운데 2,500㎡(99.9% 초과)가 분석 범위(경주시) 밖에 있어 안쪽만 분석했습니다.",
      far: "대안의 구역에서 3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 이런 곳에서는 낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 확인하세요.",
    },
    overlap:
      "구역끼리 2,000㎡ 겹칩니다. 합친 면적에는 한 번만 넣었지만, 굴착 예상 면적과 부피에는 두 번 들어갈 수 있습니다.",
    depth: ["굴착 깊이를 적지 않은 구역 1개는 굴착 부피에서 빠졌습니다.", "굴착 깊이를 적지 않은 구역 2개는 굴착 부피에서 빠졌습니다."],
  },
  en: {
    opinions: {
      consult_first: "We suggest consulting the responsible authority first, before finalizing the plan.",
      onsite_review_first: "At the planning stage, consider an on-site check by experts first.",
      onsite_review_with_layout: "When reviewing the layout, consider an on-site check as well.",
      no_strong_signal: "The current data shows no notable signal. This does not mean there is no heritage.",
    },
    checks: {
      area_threshold: "Area threshold for impact diagnosis",
      designated_overlap: "Overlap with designated areas and protection zones",
      preservation_area: "Historic and cultural environment preservation area",
      buried_heritage_area: "Areas with recorded buried heritage and areas designated by public notice",
    },
    types: {
      tomb: "Tombs",
      buddhist: "Buddhist heritage",
      fortress: "Fortresses and government offices",
      living: "Settlement, production and other",
    },
    single: {
      smaller:
        "The zone is smaller than one cell (10,000 m²), so the results are rough. The cell size is a unit of calculation and does not mean positional accuracy.",
      water:
        "The zone has 1,340 m² of water that was not analyzed. This area is left out of the analysis. It only means that it was not analyzed because it is water, not that there is no heritage.",
      outside: "2,500 m² (12.3%) of the zone is outside the analysis area (Gyeongju), so only the part inside was analyzed.",
      almostOutside:
        "2,500 m² (more than 99.9%) of the zone is outside the analysis area (Gyeongju), so only the part inside was analyzed.",
      far: "There is no designated heritage within 3 km of the zone. Risk also reflects the distance to known heritage sites, so it can be low in places like this. This does not mean there is no heritage. Check environmental similarity as well.",
    },
    several: {
      smaller:
        "The combined area of the alternative's zones is smaller than one cell (10,000 m²), so the results are rough. The cell size is a unit of calculation and does not mean positional accuracy.",
      water:
        "The alternative's zones have 1,340 m² of water that was not analyzed. This area is left out of the analysis. It only means that it was not analyzed because it is water, not that there is no heritage.",
      outside:
        "2,500 m² (12.3%) of the alternative's zones is outside the analysis area (Gyeongju), so only the part inside was analyzed.",
      almostOutside:
        "2,500 m² (more than 99.9%) of the alternative's zones is outside the analysis area (Gyeongju), so only the part inside was analyzed.",
      far: "There is no designated heritage within 3 km of the alternative's zones. Risk also reflects the distance to known heritage sites, so it can be low in places like this. This does not mean there is no heritage. Check environmental similarity as well.",
    },
    overlap:
      "The zones overlap each other by 2,000 m². The combined area counts it only once, but the expected excavation area and volume may count it twice.",
    depth: [
      "1 zone without an excavation depth is left out of the excavation volume.",
      "2 zones without an excavation depth are left out of the excavation volume.",
    ],
  },
} as const;

const CHECK_KEYS = ["area_threshold", "designated_overlap", "preservation_area", "buried_heritage_area"] as const;
const CHECK_STATUSES_OF_FIXTURE = ["may_apply", "may_apply", "not_indicated", "unknown"] as const;

export interface AlternativeFixtureOptions {
  name?: string;
  /** 요청의 구역 이름. 개수만큼 구역 요약을 만든다. */
  zoneNames?: readonly string[];
  /** 서버 글의 언어. 영어면 유산 이름이 영어이고 `name_ko`가 한국어 이름이다. */
  language?: "ko" | "en";
}

export function makeAlternativeAnalysis(
  overrides: Partial<AlternativeAnalysis> = {},
  { name = "시험 대안 1", zoneNames = ["시험 구역 1", "시험 구역 2"], language = "ko" }: AlternativeFixtureOptions = {},
): AlternativeAnalysis {
  const texts = ALTERNATIVE_SERVER_TEXTS[language];
  const typeNames = Object.values(texts.types);
  const zone = makeZoneAnalysis();
  const single = zoneNames.length === 1;
  /** 영어 응답은 유형 이름이 영어다. */
  const part = (scale: number): ZonePart => {
    const made = zonePart(scale);
    return { ...made, types: made.types.map((type, index) => ({ ...type, name: typeNames[index]! })) };
  };
  const inside = part(2);
  const heritageName = (korean: string, english: string) =>
    language === "en" ? { name: english, name_ko: korean } : { name: korean };

  return {
    analysis: analysisInfo(),
    analyzed_at: "2026-12-31T03:00:00Z",
    alternative: {
      name,
      zone_count: zoneNames.length,
      area_m2: 103_340.5,
      sum_area_m2: single ? 103_340.5 : 105_340.5,
      overlap_area_m2: single ? 0 : 2_000,
      perimeter_m: 1_900.4,
      center: { lon: 129.301, lat: 35.901 },
      bounds: [129.3, 35.9, 129.306, 35.904],
      analyzed_area_m2: 102_000,
      excluded_area_m2: 1_340.5,
      outside_area_m2: 0,
      cell_count: 18,
    },
    inside,
    surroundings: { buffer_m: 500, ...part(20) },
    heritage: {
      overlaps: [{ ...zone.heritage.overlaps[0]!, ...heritageName("시험용 유산 1", "Test heritage 1") }],
      nearby: [{ ...zone.heritage.nearby[0]!, ...heritageName("시험용 유산 2", "Test heritage 2") }],
      nearest: { ...zone.heritage.nearest!, ...heritageName("시험용 유산 1", "Test heritage 1") },
    },
    terrain: zone.terrain,
    impact: {
      excavation_area_m2: 30_000,
      zones_assumed: 0,
      excavation_volume_m3: 240_000,
      zones_without_depth: 0,
      high_risk_area_m2: 42_000,
      excavation_in_high_risk_m2: { min: 0, max: 30_000 },
      avoidable_by_layout: true,
    },
    opinion: { key: "consult_first", text: texts.opinions.consult_first, zone_indexes: [0] },
    checks: CHECK_KEYS.map((key, index) => ({
      key,
      status: CHECK_STATUSES_OF_FIXTURE[index]!,
      title: texts.checks[key],
      detail: "시험용 설명입니다.",
      laws: [{ title: "시험용 법령 조항", url: "https://example.org/law" }],
    })),
    zones: zoneNames.map((zoneName, index) => ({
      index,
      name: zoneName,
      area_m2: 52_340.5,
      analyzed_area_m2: 51_000,
      risk_mean: 71.2,
      risk_max: 93.4,
      high_risk_percent: index === 0 ? 41.1 : 20,
      confidence_mean: 58,
      uncertainty_mean: 14,
      heritage_overlap_count: index === 0 ? 1 : 0,
      recommendation: { key: "consult_first", text: texts.opinions.consult_first, notes: [] },
      // 구역마다 따로 둔다. 같은 객체를 나눠 쓰면 시험이 한 곳을 바꿀 때 함께 바뀐다.
      impact: structuredClone(zone.impact),
      warnings: [],
    })),
    warnings: single
      ? [{ code: "zone_partly_water", message: texts.single.water }]
      : [
          { code: "zone_partly_water", message: texts.several.water },
          { code: "zones_overlap", message: texts.overlap },
        ],
    limitations: ["시험용 한계 문장입니다."],
    law_checked_on: "2026-12-20",
    source_ids: ["test_dem", "test_other"],
    ...overrides,
  };
}

export function makeQualityCheck(overrides: Partial<QualityCheck> = {}): QualityCheck {
  return {
    check_id: "not_empty",
    status: "pass",
    value: 12,
    expected: "1건 이상",
    message: "시험용 통과 검사 문장입니다.",
    items: [],
    ...overrides,
  };
}

/** 검사 결과별 건수는 적은 검사에서 센다. */
export function qualityOf(checks: readonly QualityCheck[]): NonNullable<Dataset["quality"]> {
  const count = (status: QualityCheck["status"]) => checks.filter((check) => check.status === status).length;
  return { checks, summary: { pass: count("pass"), warn: count("warn"), fail: count("fail") } };
}

export function makeDataset(overrides: Partial<Dataset> = {}): Dataset {
  return {
    dataset_id: "test_dem",
    title: "시험용 표고",
    source_org: "시험 제공 기관",
    source_url: "https://example.test/dem",
    license: "시험용 이용 조건 원문입니다.",
    license_status: "confirmed",
    attribution: ["시험용 출처 표기"],
    valid_time: "2021",
    crs: "EPSG:4326",
    geometry_type: "Raster",
    record_unit: "화소",
    spatial_resolution: "10m",
    data_status: "simulated",
    sensitive_level: "public",
    spatial_extent: "시험용 범위 설명입니다.",
    processing_crs: "EPSG:5179",
    processing: "시험용 처리 과정 설명입니다.",
    position_error: "시험용 위치 오차 설명입니다.",
    in_analysis: true,
    purpose: "시험용 쓰임 설명입니다.",
    exclusion_reason: null,
    notes: "시험용 주의 사항입니다.",
    fetched: true,
    retrieved_at: "2026-12-20T07:00:00Z",
    record_count: 1_234_567,
    quality: qualityOf([makeQualityCheck()]),
    problem: null,
    ...overrides,
  };
}

/** `makeMeta()`의 분석에 쓴 자료 둘(`test_dem`, `test_other`)과 쓰지 않은 자료 하나 */
export function makeDatasets(): Dataset[] {
  return [
    makeDataset(),
    makeDataset({
      dataset_id: "test_other",
      title: "시험용 자료",
      license: null,
      license_status: "unconfirmed",
      attribution: null,
      valid_time: null,
      crs: null,
      geometry_type: null,
      record_unit: "건",
      spatial_resolution: null,
      processing_crs: null,
      position_error: null,
      notes: null,
      record_count: 42,
      quality: qualityOf([
        makeQualityCheck(),
        makeQualityCheck({
          check_id: "area_consistency",
          status: "warn",
          value: 12,
          expected: "차이 10% 이하",
          message: "시험용 확인 필요 검사 문장입니다.",
          items: Array.from({ length: 12 }, (_, index) => `시험 항목 ${index + 1}`),
        }),
      ]),
    }),
    makeDataset({
      dataset_id: "test_unused",
      title: "시험용 겹쳐 보기 자료",
      record_unit: "장",
      in_analysis: false,
      purpose: "시험용으로 겹쳐 보는 데 쓴다는 설명입니다.",
      exclusion_reason: "시험용으로 쓰지 않은 까닭입니다.",
      notes: "시험용으로 겹쳐 보는 자료입니다.",
      fetched: false,
      retrieved_at: null,
      record_count: null,
      quality: null,
    }),
  ];
}

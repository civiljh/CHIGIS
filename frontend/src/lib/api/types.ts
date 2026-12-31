/**
 * 서버 응답과 요청의 모양(docs/API.md 1·3·4·6장). 필드 이름은 서버의 이름을 그대로 쓴다.
 * `null`이 될 수 있는 항목은 API.md 1장의 표에 있는 것뿐이다.
 */

export type MetricKey = "risk" | "confidence" | "uncertainty";
export type HeritageTypeKey = "tomb" | "buddhist" | "fortress" | "living";
export type ComponentKey = "environment" | "proximity" | "rule";
export type Level = 1 | 2 | 3 | 4 | 5;
export type DataStatus = "real" | "simulated" | "experimental" | "unknown";
export type ZoneKind = "designated" | "protection";
export interface LonLat {
  lon: number;
  lat: number;
}
export type Bounds = readonly [west: number, south: number, east: number, north: number];
export interface PolygonGeometry {
  type: "Polygon";
  coordinates: readonly (readonly (readonly [lon: number, lat: number])[])[];
}
export interface LevelValue {
  score: number;
  level: Level;
  label: string;
}

/* ---------------------------------------------------------------- 분석 정보 (3장) */

export interface AnalysisInfo {
  analysis_id: string;
  created_at: string;
  model_version: string;
  feature_set_version: string;
  data_status: DataStatus;
}

export interface MetaLayers {
  grid: { url: string; min_zoom: number; max_zoom: number };
  boundary: { url: string };
  excluded: { url: string };
  waterways: { url: string };
  heritage: { url: string };
  heritage_points: { url: string };
}

export interface LevelClass {
  level: Level;
  label: string;
  min: number;
  max: number;
}

export interface Metric {
  key: MetricKey;
  name: string;
  description: string;
  classes: readonly LevelClass[];
}

export interface HeritageTypeInfo {
  key: HeritageTypeKey;
  name: string;
  site_count: number;
  weight: number;
  components: readonly ComponentKey[];
  small_sample: boolean;
}

export interface Captured {
  area_percent: number;
  site_percent: number | null;
  low: number | null;
  high: number | null;
}

export interface ValidationComparison {
  /** `random`, `proximity_only`, `environment_only`, `without_rule` */
  key: string;
  name: string;
  captured: readonly Captured[];
}

export interface ValidationByDistance {
  buffer_m: number;
  full: readonly Captured[];
  proximity_only: readonly Captured[];
  environment_only: readonly Captured[];
}

export interface ValidationLater {
  site_count: number;
  full: readonly Captured[];
  proximity_only: readonly Captured[];
  environment_only: readonly Captured[];
}

export interface ValidationLaterApart extends ValidationLater {
  min_distance_m: number;
}

export interface ValidationByYear {
  known_until: number;
  known_count: number;
  later: ValidationLater;
  later_apart: ValidationLaterApart;
}

export interface Validation {
  method: string;
  site_count: number;
  block_count: number;
  buffer_m: number;
  interval_percent: number;
  captured: readonly Captured[];
  comparisons: readonly ValidationComparison[];
  by_distance: readonly ValidationByDistance[];
  by_year: readonly ValidationByYear[];
  findings: readonly string[];
  caveats: readonly string[];
}

/* 모델 비교(`chigis compare-models`)의 결과. 여기의 모델은 위험도에 쓰지 않는다. */

export type ComparisonModelKey = "current" | "random_forest" | "xgboost" | "ensemble";
/** 지금 방식(`current`)과 견주는 모델 */
export type ComparedModelKey = Exclude<ComparisonModelKey, "current">;

export interface ComparisonModel {
  key: ComparisonModelKey;
  name: string;
  /** 모델마다 항목이 다르다. 화면에서는 읽지 않는다. */
  settings: Readonly<Record<string, unknown>>;
}

/** 모델에서 지금 방식을 뺀 값(%p)과 그 범위 */
export interface ModelDifference {
  area_percent: number;
  difference: number;
  low: number;
  high: number;
}

export type CapturedByModel = Readonly<Record<ComparisonModelKey, readonly Captured[]>>;
export type DifferencesByModel = Readonly<Record<ComparedModelKey, readonly ModelDifference[]>>;

export interface ComparisonByBuffer {
  buffer_m: number;
  /** 환경 유사도만 모델로 바꾼 전체 지수 */
  full: CapturedByModel;
  environment_only: CapturedByModel;
  differences: { full: DifferencesByModel; environment_only: DifferencesByModel };
}

export interface AdoptionResult {
  key: ComparedModelKey;
  met: boolean;
  reasons: readonly string[];
}

export interface ModelComparison {
  analysis_id: string;
  created_at: string;
  site_count: number;
  block_count: number;
  interval_percent: number;
  bootstrap_runs: number;
  seed: number;
  models: readonly ComparisonModel[];
  by_buffer: readonly ComparisonByBuffer[];
  adoption: { rule: string; models: readonly AdoptionResult[] };
  findings: readonly string[];
  caveats: readonly string[];
}

export interface SourceInfo {
  dataset_id: string;
  title: string;
  attribution: readonly string[];
  retrieved_at: string | null;
}

export interface Meta {
  analysis: AnalysisInfo;
  study_area: { name: string; bounds: Bounds; land_area_m2: number };
  grid: { cell_size_m: number; crs: string; cell_count: number };
  layers: MetaLayers;
  metrics: readonly Metric[];
  heritage_types: readonly HeritageTypeInfo[];
  validation: Validation | null;
  limitations: readonly string[];
  sources: readonly SourceInfo[];
  /** 분석에 넣지 못한 입력과 그 이유. 값을 지어내지 않고 비워 둔 입력이다. */
  missing_inputs: readonly MissingInputReason[];
  /** 모델 비교를 하지 않았거나 다른 분석의 것이면 `null` */
  model_comparison: ModelComparison | null;
}

/* ---------------------------------------------------------------- 격자 상세 (4장) */

export interface RiskValue extends LevelValue {
  dominant_type: HeritageTypeKey;
}

export interface Deduction {
  key: string;
  label: string;
  points: number;
  scope: "city" | "cell";
}

export interface ConfidenceValue extends LevelValue {
  deductions: readonly Deduction[];
}

export interface Factor {
  feature: string;
  name: string;
  value: number;
  unit: string;
  range_min: number | null;
  range_max: number | null;
  site_percent: number | null;
  area_percent: number | null;
}

export interface RuleGrade {
  feature: string;
  name: string;
  value: number;
  unit: string;
  grade: Level;
}

export interface EnvironmentComponent {
  key: "environment";
  name: string;
  score: number;
  factors: readonly Factor[];
}

export interface ProximityComponent {
  key: "proximity";
  name: string;
  score: number;
  nearest_site_m: number;
  decay_m: number;
}

export interface RuleComponent {
  key: "rule";
  name: string;
  score: number;
  grades: readonly RuleGrade[];
  source: { title: string; url: string };
}

export type CellComponent = EnvironmentComponent | ProximityComponent | RuleComponent;

export interface CellType {
  key: HeritageTypeKey;
  name: string;
  score: number;
  level: Level;
  label: string;
  site_count: number;
  small_sample: boolean;
  components: readonly CellComponent[];
}

export interface TerrainValue {
  key: string;
  name: string;
  value: number;
  unit: string;
  source_id: string;
}

export interface MissingInput {
  key: string;
  name: string;
}

export interface MissingInputReason extends MissingInput {
  reason: string;
}

export interface HeritageRef {
  code: string;
  name: string;
  /** 영어로 받은 응답에만 있는 원래 한국어 이름(docs/API.md 12장) */
  name_ko?: string;
  designation: string;
  zone: ZoneKind;
  type: HeritageTypeKey | null;
  era: string | null;
}

export interface NearbyHeritage extends HeritageRef {
  distance_m: number;
}

export interface Warning {
  code: string;
  message: string;
}

export interface CellDetail {
  cell_id: string;
  analysis: AnalysisInfo;
  center: LonLat;
  polygon: PolygonGeometry;
  risk: RiskValue;
  environment: LevelValue;
  confidence: ConfidenceValue;
  uncertainty: LevelValue;
  types: readonly CellType[];
  terrain: readonly TerrainValue[];
  missing_inputs: readonly MissingInput[];
  heritage: { overlaps: readonly HeritageRef[]; nearest: NearbyHeritage | null };
  warnings: readonly Warning[];
  limitations: readonly string[];
  source_ids: readonly string[];
}

/* ---------------------------------------------------------------- 구역 분석 (6장) */

export type DevelopmentType =
  | "housing"
  | "commercial"
  | "industrial"
  | "road"
  | "public"
  | "energy"
  | "other";

/** 요청에서는 숫자 항목을 생략하거나 `null`로 줄 수 있다. 응답은 모든 항목이 있다. */
export interface ZoneConditions {
  development_type: DevelopmentType;
  building_area_m2?: number | null;
  infrastructure_area_m2?: number | null;
  floors_above?: number | null;
  floors_below?: number | null;
  excavation_depth_m?: number | null;
}

export interface ZoneRequest {
  name: string;
  geometry: PolygonGeometry;
  buffer_m?: number;
  conditions: ZoneConditions;
}

export interface ClassShare {
  level: Level;
  label: string;
  area_m2: number;
  percent: number;
}

export interface RiskSummary {
  mean: number;
  max: number;
  max_cell_id: string;
  classes: readonly ClassShare[];
}

export interface EnvironmentSummary {
  mean: number;
  max: number;
  classes: readonly ClassShare[];
}

export interface TypeSummary {
  key: HeritageTypeKey;
  name: string;
  mean: number;
  max: number;
  classes: readonly ClassShare[];
}

export interface ConfidenceSummary {
  mean: number;
  min: number;
  classes: readonly ClassShare[];
}

export interface UncertaintySummary {
  mean: number;
  max: number;
  classes: readonly ClassShare[];
}

export interface ZonePart {
  area_m2: number;
  risk: RiskSummary;
  environment: EnvironmentSummary;
  types: readonly TypeSummary[];
  confidence: ConfidenceSummary;
  uncertainty: UncertaintySummary;
}

/** 구역 바깥 띠. 분석할 육지가 없으면 `area_m2`가 0이고 지표는 `null`이다. */
export interface ZoneSurroundings {
  buffer_m: number;
  area_m2: number;
  risk: RiskSummary | null;
  environment: EnvironmentSummary | null;
  types: readonly TypeSummary[] | null;
  confidence: ConfidenceSummary | null;
  uncertainty: UncertaintySummary | null;
}

export interface ZoneInfo {
  name: string;
  area_m2: number;
  perimeter_m: number;
  center: LonLat;
  bounds: Bounds;
  analyzed_area_m2: number;
  excluded_area_m2: number;
  outside_area_m2: number;
  cell_count: number;
}

export interface ZoneOverlap extends HeritageRef {
  overlap_area_m2: number;
}

export interface ZoneTerrain {
  key: string;
  name: string;
  unit: string;
  mean: number;
  min: number;
  max: number;
}

export interface ZoneImpact {
  conditions: Required<ZoneConditions>;
  excavation_area_m2: number;
  excavation_area_assumed: boolean;
  excavation_volume_m3: number | null;
  high_risk_area_m2: number;
  excavation_in_high_risk_m2: { min: number; max: number };
  avoidable_by_layout: boolean | null;
}

export type CheckStatus = "may_apply" | "not_indicated" | "unknown";

export interface LawRef {
  title: string;
  url: string;
}

export interface ZoneCheck {
  key: string;
  status: CheckStatus;
  title: string;
  detail: string;
  laws: readonly LawRef[];
}

export interface Recommendation {
  key: string;
  text: string;
  notes: readonly string[];
}

export interface ZoneAnalysis {
  analysis: AnalysisInfo;
  analyzed_at: string;
  zone: ZoneInfo;
  inside: ZonePart;
  surroundings: ZoneSurroundings;
  heritage: {
    overlaps: readonly ZoneOverlap[];
    nearby: readonly NearbyHeritage[];
    nearest: NearbyHeritage | null;
  };
  terrain: readonly ZoneTerrain[];
  impact: ZoneImpact;
  checks: readonly ZoneCheck[];
  recommendation: Recommendation;
  warnings: readonly Warning[];
  limitations: readonly string[];
  law_checked_on: string;
  source_ids: readonly string[];
}

/* ---------------------------------------------------------------- 개발 대안 (ADR-0019) */

export interface AlternativeZoneRequest {
  name: string;
  geometry: PolygonGeometry;
  conditions: ZoneConditions;
}

/** 구역 여러 개를 하나의 개발 대안으로 계산하는 요청. 주변 거리는 대안마다 하나다. */
export interface AlternativeRequest {
  name: string;
  buffer_m?: number;
  zones: readonly AlternativeZoneRequest[];
}

/** 구역들을 합친 모양. 겹친 면적(`overlap_area_m2`)은 합친 면적에 한 번만 들어 있다. */
export interface AlternativeInfo extends ZoneInfo {
  zone_count: number;
  sum_area_m2: number;
  overlap_area_m2: number;
}

export interface AlternativeImpact {
  excavation_area_m2: number;
  /** 굴착 면적을 적지 않아 육지 전체로 본 구역의 수 */
  zones_assumed: number;
  excavation_volume_m3: number | null;
  zones_without_depth: number;
  high_risk_area_m2: number;
  excavation_in_high_risk_m2: { min: number; max: number };
  avoidable_by_layout: boolean | null;
}

/** 구역마다의 의견 가운데 가장 앞선 것과 그 의견이 나온 구역의 번호(0부터) */
export interface AlternativeOpinion {
  key: string;
  text: string;
  zone_indexes: readonly number[];
}

export interface AlternativeZoneSummary {
  index: number;
  name: string;
  area_m2: number;
  analyzed_area_m2: number;
  risk_mean: number;
  risk_max: number;
  high_risk_percent: number;
  confidence_mean: number;
  uncertainty_mean: number;
  heritage_overlap_count: number;
  recommendation: Recommendation;
  impact: ZoneImpact;
  warnings: readonly Warning[];
}

export interface AlternativeAnalysis {
  analysis: AnalysisInfo;
  analyzed_at: string;
  alternative: AlternativeInfo;
  inside: ZonePart;
  surroundings: ZoneSurroundings;
  heritage: ZoneAnalysis["heritage"];
  terrain: readonly ZoneTerrain[];
  impact: AlternativeImpact;
  opinion: AlternativeOpinion;
  checks: readonly ZoneCheck[];
  /** 요청의 구역 순서 그대로 */
  zones: readonly AlternativeZoneSummary[];
  warnings: readonly Warning[];
  limitations: readonly string[];
  law_checked_on: string;
  source_ids: readonly string[];
}

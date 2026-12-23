"""`data/build`의 JSON 파일을 읽는 형식. API가 쓰는 항목만 담고 나머지 키는 버린다.

형식이 어긋나면 읽을 때 오류가 나서 조회 중에 실패하지 않고 `data_not_ready`가 된다.
"""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from chigis.zone.context import MetricKey
from chigis.zone.models import ClassDefinition, DataStatus, HeritageTypeKey

ComponentKey = Literal["environment", "proximity", "rule"]


class _Document(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, allow_inf_nan=False)


# --- manifest.json -------------------------------------------------------------------------------


class InputRecord(_Document):
    retrieved_at: AwareDatetime | None


class OutputRecord(_Document):
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0)


class ManifestDocument(_Document):
    analysis_id: str = Field(min_length=1)
    created_at: AwareDatetime
    model_version: str
    feature_set_version: str
    data_status: DataStatus
    cell_count: int = Field(ge=1)
    inputs: dict[str, InputRecord]
    outputs: dict[str, OutputRecord]


# --- features.json -------------------------------------------------------------------------------
# 격자 피처 단계의 기록. API는 분석에 넣지 못한 입력의 이유(`description`)만 쓴다.


class FeatureEntry(_Document):
    name: str
    status: Literal["available", "missing"]
    description: str = Field(min_length=1)


class FeaturesDocument(_Document):
    features: list[FeatureEntry]


# --- risk_model.json -----------------------------------------------------------------------------


class StudyArea(_Document):
    name: str
    bounds: tuple[float, float, float, float]
    land_area_m2: int


class GridInfo(_Document):
    cell_size_m: int
    crs: str
    cell_count: int


class MetricInfo(_Document):
    key: MetricKey
    name: str
    description: str
    classes: list[ClassDefinition] = Field(min_length=5, max_length=5)


class ComponentInfo(_Document):
    key: ComponentKey
    name: str


class Bin(_Document):
    area_percent: float | None
    site_percent: float | None
    range_min: float | None
    range_max: float | None


class Factor(_Document):
    feature: str
    name: str
    unit: str
    edges: list[float]
    bins: list[Bin]


class HeritageTypeInfo(_Document):
    key: HeritageTypeKey
    name: str
    site_count: int
    weight: float
    components: list[ComponentKey]
    small_sample: bool
    decay_m: float
    environment_factors: list[Factor] | None


class RuleFeatureInfo(_Document):
    feature: str
    name: str
    unit: str
    edges: list[float]
    grades: list[int]


class RuleSource(_Document):
    title: str
    url: str


class RuleInfo(_Document):
    features: list[RuleFeatureInfo]
    source: RuleSource


class CityDeduction(_Document):
    key: str
    label: str
    points: float
    scope: Literal["city"]


class CellDeduction(_Document):
    key: str
    label: str
    scope: Literal["cell"]
    column: str


class ConfidenceInfo(_Document):
    city_deductions: list[CityDeduction]
    cell_deductions: list[CellDeduction]


class TerrainInfo(_Document):
    key: str
    name: str
    unit: str
    source_id: str


class MissingInput(_Document):
    key: str
    name: str


class ModelDocument(_Document):
    analysis_id: str
    model_version: str
    feature_set_version: str
    data_status: DataStatus
    study_area: StudyArea
    grid: GridInfo
    metrics: list[MetricInfo]
    components: list[ComponentInfo]
    heritage_types: list[HeritageTypeInfo]
    rule: RuleInfo
    confidence: ConfidenceInfo
    terrain: list[TerrainInfo]
    missing_inputs: list[MissingInput]
    limitations: list[str]
    source_ids: list[str]


# --- validation.json -----------------------------------------------------------------------------


class Captured(_Document):
    area_percent: int
    site_percent: float | None
    low: float | None
    high: float | None


class Comparison(_Document):
    key: str
    name: str
    captured: list[Captured]


class DistanceResult(_Document):
    buffer_m: int
    full: list[Captured]
    proximity_only: list[Captured]
    environment_only: list[Captured]


class LaterResult(_Document):
    site_count: int
    full: list[Captured]
    proximity_only: list[Captured]
    environment_only: list[Captured]


class LaterApartResult(_Document):
    min_distance_m: int
    site_count: int
    full: list[Captured]
    proximity_only: list[Captured]
    environment_only: list[Captured]


class YearResult(_Document):
    known_until: int
    known_count: int
    later: LaterResult
    later_apart: LaterApartResult


class ValidationDocument(_Document):
    analysis_id: str
    method: str
    site_count: int
    block_count: int
    buffer_m: int
    interval_percent: int
    captured: list[Captured]
    comparisons: list[Comparison]
    by_distance: list[DistanceResult]
    by_year: list[YearResult]
    findings: list[str]
    caveats: list[str]


# --- model_comparison.json -----------------------------------------------------------------------
# `chigis compare-models`의 결과. manifest에 없는 파일이다. 응답에 싣지 않는 `sensitivity`와
# `package_versions`는 버린다.

ComparisonModelKey = Literal["current", "random_forest", "xgboost", "ensemble"]
ComparedModelKey = Literal["random_forest", "xgboost", "ensemble"]


class Difference(_Document):
    area_percent: int
    difference: float
    low: float
    high: float


class CapturedByModel(_Document):
    current: list[Captured]
    random_forest: list[Captured]
    xgboost: list[Captured]
    ensemble: list[Captured]


class DifferencesByModel(_Document):
    random_forest: list[Difference]
    xgboost: list[Difference]
    ensemble: list[Difference]


class ComparisonDifferences(_Document):
    full: DifferencesByModel
    environment_only: DifferencesByModel


class ComparisonByBuffer(_Document):
    buffer_m: int
    full: CapturedByModel
    environment_only: CapturedByModel
    differences: ComparisonDifferences


class ComparisonModel(_Document):
    key: ComparisonModelKey
    name: str
    settings: dict[str, JsonValue]


class AdoptionResult(_Document):
    key: ComparedModelKey
    met: bool
    reasons: list[str]


class Adoption(_Document):
    rule: str
    models: list[AdoptionResult]


class ComparisonHeader(_Document):
    """어느 분석의 비교인지만 읽는다. 다른 분석의 비교는 형식을 따지지 않는다."""

    analysis_id: str = Field(min_length=1)


class ModelComparisonDocument(ComparisonHeader):
    created_at: date
    site_count: int
    block_count: int
    interval_percent: int
    bootstrap_runs: int
    seed: int
    models: list[ComparisonModel]
    by_buffer: list[ComparisonByBuffer]
    adoption: Adoption
    findings: list[str]
    caveats: list[str]

"""`data/build`의 JSON 파일을 읽는 형식. API가 쓰는 항목만 담고 나머지 키는 버린다.

형식이 어긋나면 읽을 때 오류가 나서 조회 중에 실패하지 않고 `data_not_ready`가 된다.
"""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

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

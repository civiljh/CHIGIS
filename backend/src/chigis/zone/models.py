"""구역 분석의 요청·응답 형식. 키와 형식은 docs/API.md 6장과 같아야 한다.

- 값이 없으면 키를 빼지 않고 `None`(JSON `null`)을 준다.
- 요청 모델은 모르는 키를 거부한다. 오타가 조용히 무시되어 기본값이 쓰이는 일을 막기 위해서다.
- 경위도 범위(경도 ±180, 위도 ±90)와 숫자 범위는 여기서 검사한다(`validation_error`).
  도형 자체의 올바름(자기 교차, 닫힘, 꼭짓점 수, 면적)은 `zone.geometry`가 검사한다.
"""

from datetime import date
from typing import Annotated, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

HeritageTypeKey = Literal["tomb", "buddhist", "fortress", "living"]
ZoneKind = Literal["designated", "protection"]
DevelopmentType = Literal[
    "housing", "commercial", "industrial", "road", "public", "energy", "other"
]
DataStatus = Literal["real", "simulated", "experimental", "unknown"]
CheckKey = Literal[
    "area_threshold", "designated_overlap", "preservation_area", "buried_heritage_area"
]
CheckStatus = Literal["may_apply", "not_indicated", "unknown"]
RecommendationKey = Literal[
    "consult_first", "onsite_review_first", "onsite_review_with_layout", "no_strong_signal"
]
WarningCode = Literal[
    "zone_smaller_than_cell",
    "zone_partly_water",
    "zone_partly_outside",
    "excavation_exceeds_zone",
    "far_from_known_sites",
]
TerrainKey = Literal["elevation_m", "slope_deg", "dist_water_m"]

HERITAGE_TYPE_KEYS: Final[tuple[HeritageTypeKey, ...]] = ("tomb", "buddhist", "fortress", "living")

DEFAULT_BUFFER_M: Final = 500
MIN_BUFFER_M: Final = 100
MAX_BUFFER_M: Final = 1000
MAX_NAME_LENGTH: Final = 50

# 입력 조건의 상한. 건축·도로 면적은 그릴 수 있는 구역의 최대 면적(100㎢)과 같다.
MAX_CONDITION_AREA_M2: Final = 100_000_000
MAX_EXCAVATION_DEPTH_M: Final = 1000
MAX_FLOORS: Final = 200


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- 요청 -----------------------------------------------------------------------------------

Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Position = tuple[Longitude, Latitude]


class PolygonGeometry(_Model):
    """GeoJSON Polygon. 좌표는 EPSG:4326의 [경도, 위도]이고 첫 고리가 바깥, 나머지가 구멍이다."""

    type: Literal["Polygon"]
    coordinates: list[list[Position]] = Field(min_length=1)


class DevelopmentConditions(_Model):
    """개발 조건. 유형을 뺀 나머지는 비워 둘 수 있다. 층수는 계산에 쓰지 않는다."""

    development_type: DevelopmentType
    building_area_m2: float | None = Field(
        default=None, ge=0, le=MAX_CONDITION_AREA_M2, allow_inf_nan=False
    )
    infrastructure_area_m2: float | None = Field(
        default=None, ge=0, le=MAX_CONDITION_AREA_M2, allow_inf_nan=False
    )
    floors_above: int | None = Field(default=None, ge=0, le=MAX_FLOORS)
    floors_below: int | None = Field(default=None, ge=0, le=MAX_FLOORS)
    excavation_depth_m: float | None = Field(
        default=None, ge=0, le=MAX_EXCAVATION_DEPTH_M, allow_inf_nan=False
    )


class ZoneRequest(_Model):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    geometry: PolygonGeometry
    buffer_m: int = Field(default=DEFAULT_BUFFER_M, ge=MIN_BUFFER_M, le=MAX_BUFFER_M)
    conditions: DevelopmentConditions


# --- 분석 결과의 공통 정보와 입력 자료의 등급 정의 ---------------------------------------------


class AnalysisInfo(_Model):
    """어떤 분석 결과를 바탕으로 계산했는지. `GET /api/v1/meta`의 `analysis`와 같다."""

    analysis_id: str
    created_at: AwareDatetime
    model_version: str
    feature_set_version: str
    data_status: DataStatus


class ClassDefinition(_Model):
    """지표의 등급 하나. 경계값은 위 등급에 속하므로 `min`은 포함, `max`는 다음 등급의 `min`이다."""

    level: int = Field(ge=1, le=5)
    label: str
    min: float
    max: float


# --- 응답 -----------------------------------------------------------------------------------


class LonLat(_Model):
    lon: float
    lat: float


class ZoneInfo(_Model):
    name: str
    area_m2: float
    perimeter_m: float
    center: LonLat
    bounds: tuple[float, float, float, float]
    analyzed_area_m2: float
    excluded_area_m2: float
    outside_area_m2: float
    cell_count: int


class ClassArea(_Model):
    level: int
    label: str
    area_m2: float
    percent: float


class RiskSummary(_Model):
    mean: float
    max: float
    max_cell_id: str
    classes: list[ClassArea]


class EnvironmentSummary(_Model):
    """위험도 요소 중 지형 조건만 본 값. 네 번째 지표가 아니며 등급 이름은 위험도의 것을 쓴다."""

    mean: float
    max: float
    classes: list[ClassArea]


class TypeSummary(_Model):
    key: HeritageTypeKey
    name: str
    mean: float
    max: float
    classes: list[ClassArea]


class ConfidenceSummary(_Model):
    mean: float
    min: float
    classes: list[ClassArea]


class UncertaintySummary(_Model):
    mean: float
    max: float
    classes: list[ClassArea]


class InsideSummary(_Model):
    area_m2: float
    risk: RiskSummary
    environment: EnvironmentSummary
    types: list[TypeSummary]
    confidence: ConfidenceSummary
    uncertainty: UncertaintySummary


class SurroundingsSummary(_Model):
    """구역 바깥 띠. 분석할 육지가 없으면 `area_m2`가 0이고 나머지는 `None`이다."""

    buffer_m: int
    area_m2: float
    risk: RiskSummary | None
    environment: EnvironmentSummary | None
    types: list[TypeSummary] | None
    confidence: ConfidenceSummary | None
    uncertainty: UncertaintySummary | None


class HeritageOverlap(_Model):
    code: str
    name: str
    designation: str
    zone: ZoneKind
    type: HeritageTypeKey | None
    era: str | None
    overlap_area_m2: float


class HeritageDistance(_Model):
    code: str
    name: str
    designation: str
    zone: ZoneKind
    type: HeritageTypeKey | None
    era: str | None
    distance_m: float


class HeritageSummary(_Model):
    overlaps: list[HeritageOverlap]
    nearby: list[HeritageDistance]
    nearest: HeritageDistance | None


class TerrainSummary(_Model):
    key: TerrainKey
    name: str
    unit: str
    mean: float
    min: float
    max: float


class ExcavationRange(_Model):
    min: float
    max: float


class ImpactSummary(_Model):
    conditions: DevelopmentConditions
    excavation_area_m2: float
    excavation_area_assumed: bool
    excavation_volume_m3: float | None
    high_risk_area_m2: float
    excavation_in_high_risk_m2: ExcavationRange
    avoidable_by_layout: bool | None


class LawLink(_Model):
    title: str
    url: str


class ZoneCheck(_Model):
    key: CheckKey
    status: CheckStatus
    title: str
    detail: str
    laws: list[LawLink]


class Recommendation(_Model):
    key: RecommendationKey
    text: str
    notes: list[str]


class ZoneWarning(_Model):
    code: WarningCode
    message: str


class ZoneAnalysis(_Model):
    analysis: AnalysisInfo
    analyzed_at: AwareDatetime
    zone: ZoneInfo
    inside: InsideSummary
    surroundings: SurroundingsSummary
    heritage: HeritageSummary
    terrain: list[TerrainSummary]
    impact: ImpactSummary
    checks: list[ZoneCheck]
    recommendation: Recommendation
    warnings: list[ZoneWarning]
    limitations: list[str]
    law_checked_on: date
    source_ids: list[str]

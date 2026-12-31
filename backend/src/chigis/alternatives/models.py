"""개발 대안 분석의 요청·응답 형식 (ADR-0019). 구역 하나의 도형과 조건, 결과의 공통 부분은 구역
분석의 모델(`zone.models`)을 그대로 쓴다. 값이 없으면 키를 빼지 않고 `null`을 준다.
"""

from datetime import date
from typing import Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from chigis.zone.models import (
    DEFAULT_BUFFER_M,
    MAX_BUFFER_M,
    MAX_NAME_LENGTH,
    MIN_BUFFER_M,
    AnalysisInfo,
    DevelopmentConditions,
    ExcavationRange,
    HeritageSummary,
    ImpactSummary,
    InsideSummary,
    LonLat,
    PolygonGeometry,
    Recommendation,
    RecommendationKey,
    SurroundingsSummary,
    TerrainSummary,
    ZoneCheck,
    ZoneWarning,
)

MAX_ZONES: Final = 10

AlternativeWarningCode = Literal[
    "zone_smaller_than_cell",
    "zone_partly_water",
    "zone_partly_outside",
    "zones_overlap",
    "depth_missing",
    "far_from_known_sites",
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- 요청 -----------------------------------------------------------------------------------


class AlternativeZoneRequest(_Model):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    geometry: PolygonGeometry
    conditions: DevelopmentConditions


class AlternativeRequest(_Model):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    buffer_m: int = Field(default=DEFAULT_BUFFER_M, ge=MIN_BUFFER_M, le=MAX_BUFFER_M)
    zones: list[AlternativeZoneRequest] = Field(min_length=1, max_length=MAX_ZONES)


# --- 응답 -----------------------------------------------------------------------------------


class AlternativeInfo(_Model):
    """구역을 합친 모양. 겹친 면적은 `sum_area_m2 - area_m2`다."""

    name: str
    zone_count: int
    area_m2: float
    sum_area_m2: float
    overlap_area_m2: float
    perimeter_m: float
    center: LonLat
    bounds: tuple[float, float, float, float]
    analyzed_area_m2: float
    excluded_area_m2: float
    outside_area_m2: float
    cell_count: int


class AlternativeImpact(_Model):
    excavation_area_m2: float
    zones_assumed: int
    excavation_volume_m3: float | None
    zones_without_depth: int
    high_risk_area_m2: float
    excavation_in_high_risk_m2: ExcavationRange
    avoidable_by_layout: bool | None


class AlternativeOpinion(_Model):
    """구역마다의 의견 가운데 가장 앞선 것과, 그 의견이 나온 구역의 번호(0부터)."""

    key: RecommendationKey
    text: str
    zone_indexes: list[int]


class AlternativeZoneSummary(_Model):
    index: int
    name: str
    area_m2: float
    analyzed_area_m2: float
    risk_mean: float
    risk_max: float
    high_risk_percent: float
    confidence_mean: float
    uncertainty_mean: float
    heritage_overlap_count: int
    recommendation: Recommendation
    impact: ImpactSummary
    warnings: list[ZoneWarning]


class AlternativeWarning(_Model):
    code: AlternativeWarningCode
    message: str


class AlternativeAnalysis(_Model):
    analysis: AnalysisInfo
    analyzed_at: AwareDatetime
    alternative: AlternativeInfo
    inside: InsideSummary
    surroundings: SurroundingsSummary
    heritage: HeritageSummary
    terrain: list[TerrainSummary]
    impact: AlternativeImpact
    opinion: AlternativeOpinion
    checks: list[ZoneCheck]
    zones: list[AlternativeZoneSummary]
    warnings: list[AlternativeWarning]
    limitations: list[str]
    law_checked_on: date
    source_ids: list[str]

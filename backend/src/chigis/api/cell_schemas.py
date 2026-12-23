"""격자 상세 응답(docs/API.md 4장). 키 이름과 순서는 문서의 예시와 같다."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from chigis.zone.models import AnalysisInfo, HeritageTypeKey, ZoneKind


class _Response(BaseModel):
    # NaN이 null로 나가지 않고 오류가 되게 한다.
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class PointOut(_Response):
    lon: float
    lat: float


class PolygonOut(_Response):
    type: Literal["Polygon"]
    coordinates: list[list[tuple[float, float]]] = Field(description="[경도, 위도] 고리 하나")


class ScoreOut(_Response):
    score: float
    level: int
    label: str


class RiskOut(ScoreOut):
    dominant_type: HeritageTypeKey


class DeductionOut(_Response):
    key: str
    label: str
    points: float
    scope: Literal["city", "cell"]


class ConfidenceOut(ScoreOut):
    deductions: list[DeductionOut] = Field(description="감점의 합은 100 − score와 같다")


class FactorOut(_Response):
    feature: str
    name: str
    value: float
    unit: str
    range_min: float | None
    range_max: float | None
    site_percent: float | None = Field(description="그 유형 유산 가운데 같은 구간의 비율")
    area_percent: float | None = Field(description="시 면적 가운데 같은 구간의 비율")


class EnvironmentComponentOut(_Response):
    key: Literal["environment"]
    name: str
    score: float
    factors: list[FactorOut]


class ProximityComponentOut(_Response):
    key: Literal["proximity"]
    name: str
    score: float
    nearest_site_m: float
    decay_m: float


class GradeOut(_Response):
    feature: str
    name: str
    value: float
    unit: str
    grade: int


class RuleSourceOut(_Response):
    title: str
    url: str


class RuleComponentOut(_Response):
    key: Literal["rule"]
    name: str
    score: float
    grades: list[GradeOut]
    source: RuleSourceOut


ComponentOut = Annotated[
    EnvironmentComponentOut | ProximityComponentOut | RuleComponentOut,
    Field(discriminator="key"),
]


class TypeOut(_Response):
    key: HeritageTypeKey
    name: str
    score: float
    level: int
    label: str
    site_count: int
    small_sample: bool
    components: list[ComponentOut]


class TerrainOut(_Response):
    key: str
    name: str
    value: float
    unit: str
    source_id: str


class MissingInputOut(_Response):
    key: str
    name: str


class HeritageOut(_Response):
    code: str
    name: str
    designation: str
    zone: ZoneKind
    type: HeritageTypeKey | None
    era: str | None


class NearestHeritageOut(HeritageOut):
    distance_m: float = Field(description="격자 중심에서 구역 경계까지(안이면 0)")


class CellHeritageOut(_Response):
    overlaps: list[HeritageOut]
    nearest: NearestHeritageOut | None


class CellWarningOut(_Response):
    code: Literal["far_from_known_sites"]
    message: str


class CellResponse(_Response):
    cell_id: str
    analysis: AnalysisInfo
    center: PointOut
    polygon: PolygonOut
    risk: RiskOut
    environment: ScoreOut
    confidence: ConfidenceOut
    uncertainty: ScoreOut
    types: list[TypeOut] = Field(description="점수가 높은 순서로 항상 4개")
    terrain: list[TerrainOut]
    missing_inputs: list[MissingInputOut]
    heritage: CellHeritageOut
    warnings: list[CellWarningOut]
    limitations: list[str]
    source_ids: list[str]

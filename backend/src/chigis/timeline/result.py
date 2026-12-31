"""`data/timeline/timeline.json`의 형식(연도별 변화, ADR-0020)과 그것이 가리키는 타일의 이름.

서버가 가져오는 모듈이라 계산에 쓰는 큰 라이브러리는 가져오지 않는다. 점수는 그해까지 지정된
유산만으로 지금의 계산식을 다시 돌린 종합 점수다. 확률이나 정확도가 아니다.
"""

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from chigis.results_tiles import ResultTiles, TiledDocument

DIRNAME: Final = "timeline"
DOCUMENT_NAME: Final = "timeline.json"
TILES_NAME: Final = "timeline.pmtiles"
TILE_LAYER: Final = "timeline"
"""타일 속성: `e`, `n`, `s<해>`(정수 점수), `b<해>`(시가지로 잡힌 화소의 비율 %)."""

ChangeClassId = Literal["up_large", "up", "similar", "down", "down_large"]

_Sha256: Final = r"^[0-9a-f]{64}$"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class TimelineSource(_Model):
    dataset_id: str
    title: str
    attribution: list[str]


class TimelineLevel(_Model):
    """위험도 등급의 경계. `GET /api/v1/meta`의 위험도 등급과 같은 값과 이름이다."""

    level: int = Field(ge=1, le=5)
    name: str
    min: float
    max: float


class TimelineChangeClass(_Model):
    """두 해의 정수 점수 차이(고른 해 − 견줄 해)의 분류. `min`, `max`는 모두 포함한다."""

    id: ChangeClassId
    name: str
    min: int = Field(ge=-100, le=100)
    max: int = Field(ge=-100, le=100)


class TimelineTypeCount(_Model):
    type: str
    name: str
    count: int = Field(ge=0)


class TimelineKnownType(TimelineTypeCount):
    few: bool
    """그해에 알려진 건수가 환경 요소를 쓰는 기준(20건)보다 적다."""


class TimelineKnown(_Model):
    total: int = Field(ge=0)
    by_type: list[TimelineKnownType]


class TimelineAdded(_Model):
    total: int = Field(ge=0)
    by_type: list[TimelineTypeCount]


class TimelineChange(_Model):
    from_year: int
    counts: list[int] = Field(min_length=5, max_length=5)
    """`change_classes` 순서의 칸 수."""


class TimelineAgainstOfficial(_Model):
    rank_correlation: float | None = Field(ge=-1, le=1)
    """그해의 점수와 지금 점수의 순위상관(Spearman). 값이 모두 같으면 null."""
    same_level_cells: int = Field(ge=0)
    matrix: list[list[int]] = Field(min_length=5, max_length=5)
    """줄 = 그해의 등급, 칸 = 지금의 등급(1–5), 값 = 칸 수."""


class TimelineCaptured(_Model):
    """그해의 지수에서 상위 `area_percent`% 면적에 있던 비율과 90% 범위(%)."""

    area_percent: int
    site_percent: float | None
    low: float | None
    high: float | None


class TimelineLaterGroup(_Model):
    site_count: int = Field(ge=0)
    block_count: int = Field(ge=0)
    captured: list[TimelineCaptured]


class TimelineLaterApartGroup(TimelineLaterGroup):
    min_distance_m: int
    """이 거리(m)보다 멀리, 그해까지 지정된 유산에서 떨어진 것만 센다."""


class TimelineLater(_Model):
    later: TimelineLaterGroup
    later_apart: TimelineLaterApartGroup


class TimelineSettledLevel(_Model):
    level: int = Field(ge=1, le=5)
    name: str
    cells: int = Field(ge=0)
    settled_km2: float = Field(ge=0)
    share_percent: float | None = Field(ge=0, le=100)
    """그 등급 땅의 넓이에서 시가지가 차지하는 비율."""


class TimelineSettled(_Model):
    area_km2: float = Field(ge=0)
    share_percent: float = Field(ge=0, le=100)
    """분석한 땅 전체에서 시가지가 차지하는 비율."""
    by_level: list[TimelineSettledLevel]


class TimelineYear(_Model):
    year: int
    is_official: bool
    known: TimelineKnown
    added: TimelineAdded
    changes: list[TimelineChange]
    """앞선 기준 해마다 하나씩, 가까운 해부터."""
    against_official: TimelineAgainstOfficial | None
    later: TimelineLater | None
    settled: TimelineSettled | None


class TimelineSite(_Model):
    code: str
    name: str
    type: str
    year: int
    """법으로 지정된 해. 발견되거나 알려진 해가 아니다."""
    lon: float
    lat: float


class TimelineTiles(ResultTiles):
    layer: str
    min_zoom: int = Field(ge=0)
    max_zoom: int = Field(ge=0)
    count: int = Field(gt=0)
    """타일 수."""
    bounds: tuple[float, float, float, float]
    """(west, south, east, north), EPSG:4326."""


class TimelineDocument(TiledDocument):
    """`timeline.json`."""

    analysis_id: str
    model_version: str
    data_status: Literal["experimental"]
    cell_count: int = Field(gt=0)
    limitations: list[str]
    sources: list[TimelineSource]
    levels: list[TimelineLevel]
    change_classes: list[TimelineChangeClass]
    years: list[TimelineYear]
    sites: list[TimelineSite]
    tiles: TimelineTiles

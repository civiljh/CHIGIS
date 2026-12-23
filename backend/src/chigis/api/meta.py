"""`GET /api/v1/meta` — 분석 결과의 공통 정보(docs/API.md 3장).

문서에 있는 키만 준다. 산출물에 있는 다른 항목(`sites_left_min`, `block_count` 등)은 싣지 않는다.
"""

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Final

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from chigis.api.analysis import ANALYSIS_RESPONSES, require_snapshot
from chigis.api.dependencies import get_analysis_store
from chigis.catalog.store import CatalogError
from chigis.errors import AppError
from chigis.store import AnalysisSnapshot, AnalysisStore, Source
from chigis.store.documents import ComponentKey
from chigis.zone.context import METRIC_KEYS, MetricKey
from chigis.zone.models import (
    HERITAGE_TYPE_KEYS,
    AnalysisInfo,
    ClassDefinition,
    HeritageTypeKey,
)

logger = logging.getLogger(__name__)

# docs/API.md 2장의 벡터 타일 줌 범위
GRID_MIN_ZOOM: Final = 8
GRID_MAX_ZOOM: Final = 13
CATALOG_UNAVAILABLE_MESSAGE: Final = "데이터 카탈로그를 읽을 수 없습니다."


class _Response(BaseModel):
    # NaN이 null로 나가지 않고 오류가 되게 한다.
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class StudyAreaOut(_Response):
    name: str
    bounds: tuple[float, float, float, float] = Field(description="[서, 남, 동, 북] 경위도")
    land_area_m2: int


class GridOut(_Response):
    cell_size_m: int
    crs: str
    cell_count: int


class GridLayerOut(_Response):
    url: str
    min_zoom: int
    max_zoom: int


class LayerOut(_Response):
    url: str


class LayersOut(_Response):
    grid: GridLayerOut
    boundary: LayerOut
    excluded: LayerOut
    waterways: LayerOut
    heritage: LayerOut
    heritage_points: LayerOut


class MetricOut(_Response):
    key: MetricKey
    name: str
    description: str
    classes: list[ClassDefinition]


class HeritageTypeOut(_Response):
    key: HeritageTypeKey
    name: str
    site_count: int
    weight: float
    components: list[ComponentKey]
    small_sample: bool


class CapturedOut(_Response):
    area_percent: int
    site_percent: float | None
    low: float | None
    high: float | None


class ComparisonOut(_Response):
    key: str
    name: str
    captured: list[CapturedOut]


class DistanceOut(_Response):
    buffer_m: int
    full: list[CapturedOut]
    proximity_only: list[CapturedOut]
    environment_only: list[CapturedOut]


class LaterOut(_Response):
    site_count: int
    full: list[CapturedOut]
    proximity_only: list[CapturedOut]
    environment_only: list[CapturedOut]


class LaterApartOut(_Response):
    min_distance_m: int
    site_count: int
    full: list[CapturedOut]
    proximity_only: list[CapturedOut]
    environment_only: list[CapturedOut]


class YearOut(_Response):
    known_until: int
    known_count: int
    later: LaterOut
    later_apart: LaterApartOut


class ValidationOut(_Response):
    method: str
    site_count: int
    block_count: int
    buffer_m: int
    interval_percent: int
    captured: list[CapturedOut]
    comparisons: list[ComparisonOut]
    by_distance: list[DistanceOut]
    by_year: list[YearOut]
    findings: list[str]
    caveats: list[str]


class SourceOut(_Response):
    dataset_id: str
    title: str
    attribution: list[str]
    retrieved_at: datetime | None


class MetaResponse(_Response):
    analysis: AnalysisInfo
    study_area: StudyAreaOut
    grid: GridOut
    layers: LayersOut
    metrics: list[MetricOut]
    heritage_types: list[HeritageTypeOut]
    validation: ValidationOut | None = Field(description="검증을 건너뛰고 만든 분석이면 null")
    limitations: list[str]
    sources: list[SourceOut]


def _layers(snapshot: AnalysisSnapshot) -> LayersOut:
    def url(name: str) -> str:
        # v가 파일마다의 내용 해시라서, 바뀐 파일만 화면이 새로 받는다.
        return f"/tiles/{name}?v={snapshot.tile(name).version}"

    return LayersOut(
        grid=GridLayerOut(url=url("grid.pmtiles"), min_zoom=GRID_MIN_ZOOM, max_zoom=GRID_MAX_ZOOM),
        boundary=LayerOut(url=url("boundary.geojson")),
        excluded=LayerOut(url=url("excluded.geojson")),
        waterways=LayerOut(url=url("waterways.geojson")),
        heritage=LayerOut(url=url("heritage.geojson")),
        heritage_points=LayerOut(url=url("heritage_points.geojson")),
    )


def build_meta(snapshot: AnalysisSnapshot, sources: Sequence[Source]) -> MetaResponse:
    model = snapshot.model
    metrics = {metric.key: metric for metric in model.metrics}
    types = {item.key: item for item in model.heritage_types}
    validation = None
    if snapshot.validation is not None:
        validation = ValidationOut.model_validate(snapshot.validation, from_attributes=True)
    return MetaResponse(
        analysis=snapshot.analysis,
        study_area=StudyAreaOut.model_validate(model.study_area, from_attributes=True),
        grid=GridOut.model_validate(model.grid, from_attributes=True),
        layers=_layers(snapshot),
        metrics=[
            MetricOut.model_validate(metrics[key], from_attributes=True) for key in METRIC_KEYS
        ],
        heritage_types=[
            HeritageTypeOut.model_validate(types[key], from_attributes=True)
            for key in HERITAGE_TYPE_KEYS
        ],
        validation=validation,
        limitations=list(model.limitations),
        sources=[
            SourceOut(
                dataset_id=source.dataset_id,
                title=source.title,
                attribution=list(source.attribution),
                retrieved_at=source.retrieved_at,
            )
            for source in sources
        ],
    )


router = APIRouter(tags=["analysis"], responses=ANALYSIS_RESPONSES)


@router.get("/meta", summary="분석 결과의 공통 정보")
def get_meta(store: Annotated[AnalysisStore, Depends(get_analysis_store)]) -> MetaResponse:
    snapshot = require_snapshot(store)
    try:
        sources = store.sources(snapshot)
    except CatalogError as exc:
        logger.error("데이터 카탈로그를 읽을 수 없습니다: %s", exc)
        raise AppError("catalog_unavailable", CATALOG_UNAVAILABLE_MESSAGE, 500) from exc
    return build_meta(snapshot, sources)

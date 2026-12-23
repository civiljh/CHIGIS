"""과거 지도 `GET /api/v1/history-map`과 `GET /tiles/history.pmtiles`.

`python -m chigis.histmap`이 만든 파일을 읽으며 분석 결과와 상관없이 동작한다. 만들지 않았으면
"없음"이고, 파일이 깨졌거나 history.json의 기록과 다르면 감추지 않고 503이다.
"""

from datetime import datetime
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from chigis.api.tiles import FILE_NOT_FOUND_MESSAGE, file_response
from chigis.errors import AppError, ErrorResponse
from chigis.histmap.result import (
    TILES_NAME,
    HistoryMap,
    HistoryStore,
    HistoryUnavailableError,
    PositionCheck,
    SheetInfo,
)

UNAVAILABLE_MESSAGE: Final = (
    "과거 지도 파일을 사용할 수 없습니다. backend 폴더에서 uv run python -m chigis.histmap을 다시 "
    "실행하세요."
)
_PMTILES_MEDIA_TYPE: Final = "application/vnd.pmtiles"
_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    503: {"model": ErrorResponse, "description": UNAVAILABLE_MESSAGE},
}


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class HistoryTilesOut(_Response):
    url: str = Field(description="PMTiles 주소. v는 파일의 판")
    min_zoom: int
    max_zoom: int
    tile_size: int
    bounds: tuple[float, float, float, float] = Field(description="[서, 남, 동, 북] 경위도")


class HistoryMapOut(_Response):
    title: str
    tiles: HistoryTilesOut
    sheets: tuple[SheetInfo, ...]
    position_check: PositionCheck = Field(description="산봉우리 확인 지점에서 잰 위치 차이")
    land_covered_percent: float = Field(description="분석 육지 격자 가운데 지도가 그려진 비율")
    attribution: tuple[str, ...]
    license: str
    retrieved_at: datetime
    notes: tuple[str, ...]


class HistoryMapResponse(_Response):
    available: bool
    map: HistoryMapOut | None


def get_history_store(request: Request) -> HistoryStore:
    store: HistoryStore = request.app.state.history_store
    return store


def _current(store: HistoryStore) -> HistoryMap | None:
    try:
        return store.current()
    except HistoryUnavailableError:
        # 원인은 저장소가 로그에 남긴다.
        raise AppError("data_not_ready", UNAVAILABLE_MESSAGE, 503) from None


def _described(history: HistoryMap) -> HistoryMapOut:
    document = history.document
    tiles = document.tiles
    return HistoryMapOut(
        title=document.title,
        tiles=HistoryTilesOut(
            url=f"/tiles/{TILES_NAME}?v={history.version}",
            min_zoom=tiles.min_zoom,
            max_zoom=tiles.max_zoom,
            tile_size=tiles.tile_size,
            bounds=tiles.bounds,
        ),
        sheets=document.sheets,
        position_check=document.position_check,
        land_covered_percent=document.land_covered_percent,
        attribution=document.attribution,
        license=document.license,
        retrieved_at=document.retrieved_at,
        notes=document.notes,
    )


router = APIRouter(tags=["history-map"])
tiles_router = APIRouter(include_in_schema=False)


@router.get("/history-map", response_model=HistoryMapResponse, responses=_RESPONSES)
def history_map(
    store: Annotated[HistoryStore, Depends(get_history_store)],
) -> HistoryMapResponse:
    history = _current(store)
    if history is None:
        return HistoryMapResponse(available=False, map=None)
    return HistoryMapResponse(available=True, map=_described(history))


@tiles_router.get(f"/tiles/{TILES_NAME}")
def history_tiles(
    request: Request,
    store: Annotated[HistoryStore, Depends(get_history_store)],
    v: str | None = None,
) -> Response:
    history = _current(store)
    if history is None:
        raise AppError("not_found", FILE_NOT_FOUND_MESSAGE, 404)
    return file_response(
        request,
        content=history.content,
        sha256=history.document.tiles.sha256,
        version=history.version,
        media_type=_PMTILES_MEDIA_TYPE,
        v=v,
    )

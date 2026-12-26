"""옛 지도 읽기의 `GET /api/v1/oldmap`과 타일 `oldmap.pmtiles`, `oldmap-symbols.pmtiles`.

`python -m chigis.oldmap`이 만드는 `data/oldmap/`을 읽으며 분석 결과와 상관없이 동작한다. 만들지
않았으면 available=false(타일은 404)이고, 파일을 쓸 수 없으면 감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request, Response

from chigis.api.tiles import FILE_NOT_FOUND_MESSAGE, file_response
from chigis.errors import AppError
from chigis.oldmap.result import (
    LAND_TILES_NAME,
    SYMBOL_TILES_NAME,
    OldmapDocument,
    OldmapStore,
    TileName,
)
from chigis.results import (
    ResultResponse,
    ResultUnavailableError,
    read_result,
    unavailable_responses,
)

UNAVAILABLE_MESSAGE: Final = (
    "옛 지도 읽기 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.oldmap 명령을 다시 실행하세요."
)
_PMTILES_MEDIA_TYPE: Final = "application/vnd.pmtiles"

router = APIRouter(tags=["oldmap"])
tiles_router = APIRouter(include_in_schema=False)


def create_store(data_dir: Path) -> OldmapStore:
    return OldmapStore(data_dir)


def get_store(request: Request) -> OldmapStore:
    store: OldmapStore = request.app.state.oldmap_store
    return store


@router.get(
    "/oldmap",
    response_model=ResultResponse[OldmapDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def oldmap_result(
    store: Annotated[OldmapStore, Depends(get_store)],
) -> ResultResponse[OldmapDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[OldmapDocument](available=document is not None, result=document)


def _tiles(request: Request, store: OldmapStore, name: TileName, v: str | None) -> Response:
    try:
        tiles = store.tiles(name)
    except ResultUnavailableError:
        # 원인은 저장소가 로그에 남긴다.
        raise AppError("data_not_ready", UNAVAILABLE_MESSAGE, 503) from None
    if tiles is None:
        raise AppError("not_found", FILE_NOT_FOUND_MESSAGE, 404)
    return file_response(
        request,
        content=tiles.content,
        sha256=tiles.sha256,
        version=tiles.version,
        media_type=_PMTILES_MEDIA_TYPE,
        v=v,
    )


@tiles_router.get(f"/tiles/{LAND_TILES_NAME}")
def land_tiles(
    request: Request,
    store: Annotated[OldmapStore, Depends(get_store)],
    v: str | None = None,
) -> Response:
    return _tiles(request, store, LAND_TILES_NAME, v)


@tiles_router.get(f"/tiles/{SYMBOL_TILES_NAME}")
def symbol_tiles(
    request: Request,
    store: Annotated[OldmapStore, Depends(get_store)],
    v: str | None = None,
) -> Response:
    return _tiles(request, store, SYMBOL_TILES_NAME, v)

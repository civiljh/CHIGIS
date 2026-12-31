"""3D 지형 `GET /api/v1/terrain`과 타일 `GET /tiles/terrain.pmtiles`.

`python -m chigis.terrain`이 만드는 `data/terrain/`을 읽으며 분석 결과와 상관없이 동작한다. 만들지
않았으면 available=false(타일은 404)이고, 파일을 쓸 수 없으면 감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request, Response

from chigis.api.tiles import FILE_NOT_FOUND_MESSAGE, file_response
from chigis.errors import AppError
from chigis.results import ResultResponse, read_result, unavailable_responses
from chigis.results_tiles import TiledResultStore, read_tiles
from chigis.terrain.result import DIRNAME, DOCUMENT_NAME, TILES_NAME, TerrainDocument

UNAVAILABLE_MESSAGE: Final = (
    "3D 지형 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.terrain 명령을 다시 실행하세요."
)
_PMTILES_MEDIA_TYPE: Final = "application/vnd.pmtiles"

router = APIRouter(tags=["terrain"])
tiles_router = APIRouter(include_in_schema=False)


def create_store(data_dir: Path) -> TiledResultStore[TerrainDocument]:
    folder = data_dir / DIRNAME
    return TiledResultStore(folder / DOCUMENT_NAME, folder / TILES_NAME, TerrainDocument, "3D 지형")


def get_store(request: Request) -> TiledResultStore[TerrainDocument]:
    store: TiledResultStore[TerrainDocument] = request.app.state.terrain_store
    return store


@router.get(
    "/terrain",
    response_model=ResultResponse[TerrainDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def terrain_result(
    store: Annotated[TiledResultStore[TerrainDocument], Depends(get_store)],
) -> ResultResponse[TerrainDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[TerrainDocument](available=document is not None, result=document)


@tiles_router.get(f"/tiles/{TILES_NAME}")
def terrain_tiles(
    request: Request,
    store: Annotated[TiledResultStore[TerrainDocument], Depends(get_store)],
    v: str | None = None,
) -> Response:
    tiles = read_tiles(store, UNAVAILABLE_MESSAGE)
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

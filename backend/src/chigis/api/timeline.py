"""연도별 변화 `GET /api/v1/timeline`과 타일 `GET /tiles/timeline.pmtiles`.

`python -m chigis.timeline`이 만드는 `data/timeline/`을 읽으며 분석 결과와 상관없이 동작한다. 만들지
않았으면 available=false(타일은 404)이고, 파일을 쓸 수 없으면 감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request, Response

from chigis.api.tiles import FILE_NOT_FOUND_MESSAGE, file_response
from chigis.errors import AppError
from chigis.results import ResultResponse, read_result, unavailable_responses
from chigis.results_tiles import TiledResultStore, read_tiles
from chigis.timeline.result import DIRNAME, DOCUMENT_NAME, TILES_NAME, TimelineDocument

UNAVAILABLE_MESSAGE: Final = (
    "연도별 변화 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.timeline 명령을 다시 실행하세요."
)
_PMTILES_MEDIA_TYPE: Final = "application/vnd.pmtiles"

router = APIRouter(tags=["timeline"])
tiles_router = APIRouter(include_in_schema=False)


def create_store(data_dir: Path) -> TiledResultStore[TimelineDocument]:
    folder = data_dir / DIRNAME
    return TiledResultStore(
        folder / DOCUMENT_NAME, folder / TILES_NAME, TimelineDocument, "연도별 변화"
    )


def get_store(request: Request) -> TiledResultStore[TimelineDocument]:
    store: TiledResultStore[TimelineDocument] = request.app.state.timeline_store
    return store


@router.get(
    "/timeline",
    response_model=ResultResponse[TimelineDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def timeline_result(
    store: Annotated[TiledResultStore[TimelineDocument], Depends(get_store)],
) -> ResultResponse[TimelineDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[TimelineDocument](available=document is not None, result=document)


@tiles_router.get(f"/tiles/{TILES_NAME}")
def timeline_tiles(
    request: Request,
    store: Annotated[TiledResultStore[TimelineDocument], Depends(get_store)],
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

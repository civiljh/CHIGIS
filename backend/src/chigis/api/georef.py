"""자동 위치 맞춤 `GET /api/v1/georef`, `GET /tiles/georef.pmtiles`, `POST /api/v1/georef/fit`.

앞의 둘은 `python -m chigis.georef`가 만드는 `data/georef/`를 읽으며 분석 결과와 상관없이 동작한다.
만들지 않았으면 available=false(타일은 404)이고, 파일을 쓸 수 없으면 감추지 않고 503이다.
`fit`은 결과 파일 없이도 동작하며 아무것도 저장하지 않는다. 받은 좌표는 로그와 오류 문장에 남기지
않는다.
"""

from pathlib import Path
from typing import Annotated, Final

import numpy as np
from fastapi import APIRouter, Depends, Request, Response
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from chigis.api.privacy import private_errors
from chigis.api.tiles import FILE_NOT_FOUND_MESSAGE, file_response
from chigis.errors import AppError
from chigis.georef.fit import FitInputError, FitOutcome, fit_points
from chigis.georef.result import (
    TILES_NAME,
    GeorefDocument,
    GeorefStats,
    GeorefStore,
    LonLat,
    Offset,
    meters,
    stats_out,
)
from chigis.georef.settings import SETTINGS
from chigis.georef.transforms import NAMES, TransformId
from chigis.histmap.sheets import SHEETS, Sheet
from chigis.results import (
    ResultResponse,
    ResultUnavailableError,
    read_result,
    unavailable_responses,
)

UNAVAILABLE_MESSAGE: Final = (
    "자동 위치 맞춤 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.georef 명령을 다시 실행하세요."
)
UNKNOWN_SHEET_MESSAGE: Final = "알 수 없는 도엽입니다."
MAX_POINTS: Final = 400
_PMTILES_MEDIA_TYPE: Final = "application/vnd.pmtiles"
_SHEETS_BY_ID: Final[dict[str, Sheet]] = {sheet.sheet_id: sheet for sheet in SHEETS}

router = APIRouter(tags=["georef"])
tiles_router = APIRouter(include_in_schema=False)


def create_store(data_dir: Path) -> GeorefStore:
    return GeorefStore(data_dir)


def get_store(request: Request) -> GeorefStore:
    store: GeorefStore = request.app.state.georef_store
    return store


@router.get(
    "/georef",
    response_model=ResultResponse[GeorefDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def georef_result(
    store: Annotated[GeorefStore, Depends(get_store)],
) -> ResultResponse[GeorefDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[GeorefDocument](available=document is not None, result=document)


@tiles_router.get(f"/tiles/{TILES_NAME}")
def georef_tiles(
    request: Request,
    store: Annotated[GeorefStore, Depends(get_store)],
    v: str | None = None,
) -> Response:
    try:
        tiles = store.tiles()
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


# --- POST /fit --------------------------------------------------------------------------------


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]


class FitPointIn(_In):
    old: tuple[Longitude, Latitude] = Field(description="지금 방식으로 놓인 옛 지도 위의 자리")
    target: tuple[Longitude, Latitude] = Field(description="그 자리가 실제로 가야 할 곳")


class FitRequest(_In):
    sheet: str = Field(max_length=40, description="도엽 ID")
    transform: TransformId
    points: list[FitPointIn] = Field(min_length=1, max_length=MAX_POINTS)


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class FitPointOut(_Out):
    pixel: tuple[float, float]
    residual: Offset | None = Field(description="고른 변환의 교차검증 어긋남 [동, 북] (m)")
    fitted: Offset | None = Field(description="모든 점으로 맞춘 뒤 남은 어긋남 [동, 북] (m)")


class FitTransformOut(_Out):
    id: TransformId
    name: str
    usable: bool
    reason: str | None
    cv: GeorefStats | None


class FitGridOut(_Out):
    from_: LonLat = Field(serialization_alias="from", description="지금 방식의 자리")
    to: LonLat | None = Field(description="고른 변환의 자리. 2km 안에 기준점이 없으면 null")


class FitResponse(_Out):
    sheet: str
    transform: TransformId
    points: list[FitPointOut]
    transforms: list[FitTransformOut]
    best: TransformId | None = Field(description="교차검증 중앙값이 가장 작은 변환")
    grid: list[FitGridOut]


def _offsets(values: NDArray[np.float64]) -> list[Offset | None]:
    return [
        None if np.isnan(east) or np.isnan(north) else (meters(east), meters(north))
        for east, north in values
    ]


def _response(request: FitRequest, outcome: FitOutcome) -> FitResponse:
    residuals, fitted = _offsets(outcome.residual), _offsets(outcome.fitted)
    return FitResponse(
        sheet=request.sheet,
        transform=request.transform,
        points=[
            FitPointOut(pixel=(meters(x), meters(y)), residual=residual, fitted=left)
            for (x, y), residual, left in zip(outcome.pixels, residuals, fitted, strict=True)
        ],
        transforms=[
            FitTransformOut(
                id=result.id,
                name=NAMES[result.id],
                usable=result.usable,
                reason=result.reason,
                cv=stats_out(result.cv),
            )
            for result in outcome.transforms
        ],
        best=outcome.best,
        grid=[FitGridOut(from_=start, to=end) for start, end in outcome.grid],
    )


@router.post("/georef/fit", response_model=FitResponse, summary="기준점으로 다시 계산")
def post_fit(request: FitRequest) -> FitResponse:
    """고친 기준점으로 일곱 변환의 비교표와 어긋남을 다시 계산한다. 저장하지 않는다."""
    sheet = _SHEETS_BY_ID.get(request.sheet)
    if sheet is None:
        raise AppError("georef_unknown_sheet", UNKNOWN_SHEET_MESSAGE, 422)
    with private_errors("위치 맞춤 계산"):
        old = np.array([point.old for point in request.points], dtype=np.float64)
        target = np.array([point.target for point in request.points], dtype=np.float64)
        try:
            outcome = fit_points(sheet, request.transform, old, target, SETTINGS)
        except FitInputError as error:
            raise AppError(error.code, error.message, 422, {"point": error.point}) from None
        return _response(request, outcome)

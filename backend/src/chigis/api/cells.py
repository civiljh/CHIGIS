"""격자 상세 API (docs/API.md 4장)."""

from collections.abc import Callable
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Query

from chigis.api.analysis import ANALYSIS_RESPONSES, require_snapshot
from chigis.api.cell_detail import build_cell_response
from chigis.api.cell_schemas import CellResponse
from chigis.api.dependencies import get_analysis_store
from chigis.api.privacy import private_errors
from chigis.errors import AppError
from chigis.store import (
    AnalysisStore,
    CellNotFoundError,
    CellRecord,
    OutsideStudyAreaError,
    WaterCellError,
)

OUTSIDE_STUDY_AREA_MESSAGE: Final = "선택한 위치는 경주시 분석 범위 밖입니다."
WATER_CELL_MESSAGE: Final = "수면으로 분류되어 분석하지 않은 위치입니다."
CELL_NOT_FOUND_MESSAGE: Final = "요청한 격자를 찾을 수 없습니다."


def _find(lookup: Callable[[], CellRecord]) -> CellRecord:
    try:
        return lookup()
    except OutsideStudyAreaError:
        raise AppError("outside_study_area", OUTSIDE_STUDY_AREA_MESSAGE, 404) from None
    except WaterCellError:
        raise AppError("water_cell", WATER_CELL_MESSAGE, 404) from None
    except CellNotFoundError:
        raise AppError("cell_not_found", CELL_NOT_FOUND_MESSAGE, 404) from None


router = APIRouter(prefix="/cells", tags=["analysis"], responses=ANALYSIS_RESPONSES)


# `/{cell_id}`보다 먼저 등록해야 "at"이 격자 ID로 읽히지 않는다.
@router.get("/at", summary="좌표의 격자 상세")
def get_cell_at(
    lon: Annotated[
        float, Query(ge=-180, le=180, allow_inf_nan=False, description="경도(EPSG:4326)")
    ],
    lat: Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False, description="위도(EPSG:4326)")],
    store: Annotated[AnalysisStore, Depends(get_analysis_store)],
) -> CellResponse:
    with private_errors("좌표의 격자 상세"):
        snapshot = require_snapshot(store)
        return build_cell_response(snapshot, _find(lambda: snapshot.cell_at(lon, lat)))


@router.get("/{cell_id}", summary="격자 상세")
def get_cell(
    cell_id: str, store: Annotated[AnalysisStore, Depends(get_analysis_store)]
) -> CellResponse:
    # 저장소의 예상하지 못한 오류도 격자 ID가 든 경로와 함께 기록되지 않게 안에서 부른다.
    with private_errors("격자 상세"):
        snapshot = require_snapshot(store)
        return build_cell_response(snapshot, _find(lambda: snapshot.cell(cell_id)))

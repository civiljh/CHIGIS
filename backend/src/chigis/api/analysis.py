"""분석 결과를 쓰는 API가 함께 쓰는 것: 스냅샷 얻기와 저장소 오류의 응답."""

from typing import Any, Final

from chigis.errors import AppError, ErrorResponse
from chigis.store import AnalysisSnapshot, AnalysisStore, DataNotReadyError

DATA_NOT_READY_MESSAGE: Final = (
    "분석 데이터가 아직 없습니다. backend 폴더에서 uv run chigis fetch와 "
    "uv run chigis build를 차례로 실행하세요."
)

ANALYSIS_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    503: {"model": ErrorResponse, "description": DATA_NOT_READY_MESSAGE},
}


def require_snapshot(store: AnalysisStore) -> AnalysisSnapshot:
    """지금의 분석 결과. 요청마다 한 번만 불러 그 결과를 끝까지 쓴다."""
    try:
        return store.current()
    except DataNotReadyError:
        # 원인은 저장소가 로그에 남긴다.
        raise AppError("data_not_ready", DATA_NOT_READY_MESSAGE, 503) from None

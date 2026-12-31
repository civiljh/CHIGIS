"""개발 대안 분석의 오류 (ADR-0019). 모두 상태 422다.

대안 전체의 한도를 넘으면 대안의 오류이고, 구역 하나의 문제는 구역 분석과 같은 코드와 문장에
`details.zone_index`(0부터)를 더한다. 좌표와 구역 이름은 오류에 담지 않는다.
"""

from typing import Final

from pydantic import JsonValue

from chigis.errors import AppError
from chigis.zone.geometry import MAX_VERTICES

STATUS: Final = 422

CODE_TOO_COMPLEX: Final = "alternative_too_complex"
CODE_TOO_LARGE: Final = "alternative_too_large"

MESSAGE_TOO_COMPLEX: Final = (
    "대안의 구역이 너무 복잡합니다. "
    f"모든 구역을 합쳐 꼭짓점 {MAX_VERTICES:,}개, 선의 길이 약 300km 이하로 줄여 주세요."
)
MESSAGE_TOO_LARGE: Final = "대안의 구역을 합친 면적이 너무 넓습니다. 100㎢ 이하로 줄여 주세요."
MESSAGE_TOO_FRAGMENTED: Final = (
    "구역들이 너무 잘게 겹쳐 있어 합칠 수 없습니다. 겹치는 부분의 모양을 단순하게 고쳐 주세요."
)


def too_complex() -> AppError:
    return AppError(CODE_TOO_COMPLEX, MESSAGE_TOO_COMPLEX, STATUS)


def too_fragmented() -> AppError:
    """합친 모양이 너무 잘게 나뉜다. 코드는 `too_complex`와 같고 문장만 다르다."""
    return AppError(CODE_TOO_COMPLEX, MESSAGE_TOO_FRAGMENTED, STATUS)


def too_large() -> AppError:
    return AppError(CODE_TOO_LARGE, MESSAGE_TOO_LARGE, STATUS)


def of_zone(error: AppError, index: int) -> AppError:
    """구역 하나의 오류에 몇 번째 구역인지(0부터) 더한다."""
    details: dict[str, JsonValue] = dict(error.details) if isinstance(error.details, dict) else {}
    details["zone_index"] = index
    return AppError(error.code, error.message, error.status_code, details)

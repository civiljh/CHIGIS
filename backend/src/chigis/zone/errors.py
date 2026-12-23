"""구역 분석이 내는 오류. 모두 상태 422이고 메시지는 사용자에게 그대로 보여 줄 한국어다.

도형 검사 사유(`details.reason`)는 이 모듈의 고정된 문장만 쓴다. GEOS나 좌표 변환 오류의
원문에는 사용자가 보낸 좌표가 들어 있으므로 응답과 로그에 옮기지 않는다.
"""

from typing import Final

from chigis.errors import AppError

STATUS: Final = 422

CODE_INVALID_GEOMETRY: Final = "zone_invalid_geometry"
CODE_TOO_SMALL: Final = "zone_too_small"
CODE_TOO_LARGE: Final = "zone_too_large"
CODE_OUTSIDE: Final = "zone_outside_study_area"
CODE_NOT_ANALYZABLE: Final = "zone_not_analyzable"

MESSAGE_INVALID_GEOMETRY: Final = "구역 모양이 올바르지 않습니다."
MESSAGE_TOO_SMALL: Final = "구역이 너무 작습니다. 100㎡ 이상으로 그려 주세요."
MESSAGE_TOO_LARGE: Final = "구역이 너무 넓습니다. 100㎢ 이하로 그려 주세요."
MESSAGE_OUTSIDE: Final = "구역이 경주시 분석 범위 밖에 있습니다."
MESSAGE_NOT_ANALYZABLE: Final = "구역에 분석할 육지가 없습니다. 육지가 들어가도록 다시 그려 주세요."


def invalid_geometry(reason: str) -> AppError:
    return AppError(CODE_INVALID_GEOMETRY, MESSAGE_INVALID_GEOMETRY, STATUS, {"reason": reason})


def too_small() -> AppError:
    return AppError(CODE_TOO_SMALL, MESSAGE_TOO_SMALL, STATUS)


def too_large() -> AppError:
    return AppError(CODE_TOO_LARGE, MESSAGE_TOO_LARGE, STATUS)


def outside_study_area() -> AppError:
    return AppError(CODE_OUTSIDE, MESSAGE_OUTSIDE, STATUS)


def not_analyzable() -> AppError:
    return AppError(CODE_NOT_ANALYZABLE, MESSAGE_NOT_ANALYZABLE, STATUS)

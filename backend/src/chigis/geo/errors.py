"""지리 처리 패키지의 오류. 메시지는 사용자에게 그대로 보여 줄 수 있는 한국어 문장이다."""


class GeoError(Exception):
    """이 패키지가 의도해서 내는 오류의 공통 부모."""


class CoordinateError(GeoError, ValueError):
    """좌표가 숫자가 아니거나 도시 주변 범위를 벗어남."""


class GridError(GeoError, ValueError):
    """격자 크기나 격자 ID가 올바르지 않음."""


class InputDataError(GeoError):
    """입력 자료의 파일·좌표계·형식·범위가 약속과 다름."""


class FeatureValidationError(GeoError):
    """산출 표가 저장 전 검사를 통과하지 못함."""

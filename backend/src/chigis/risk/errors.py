"""위험도 산출 패키지의 오류. 메시지는 사용자에게 그대로 보여 줄 수 있는 한국어 문장이다."""


class RiskError(Exception):
    """이 패키지가 의도해서 내는 오류의 공통 부모."""


class RiskInputError(RiskError):
    """입력 파일이 없거나 형식·좌표계·내용이 약속과 다름."""


class RiskComputationError(RiskError):
    """계산 도중 지켜야 할 조건(유한한 값, 개수, 범위)이 깨짐."""


class OutputCheckError(RiskError):
    """산출물이 저장 전 검사를 통과하지 못함."""

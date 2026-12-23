"""모델 비교의 오류. 메시지는 사용자에게 그대로 보이는 한국어다."""

from chigis.risk.errors import RiskError


class CompareError(RiskError):
    """비교를 계속할 수 없다."""


class MissingPackagesError(CompareError):
    """모델 비교에만 쓰는 패키지가 설치되어 있지 않다."""

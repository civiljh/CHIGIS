"""위성 임베딩 비교의 오류. 메시지는 사용자에게 그대로 보이는 한국어다."""

from chigis.risk.errors import RiskError


class EmbeddingError(RiskError):
    """임베딩 비교를 계속할 수 없다."""

"""옛 지도 읽기의 종류 이름(코드)과 차례. 타일의 속성 `k`, `n`은 이 차례의 번호다."""

from typing import Final, Literal

ClassId = Literal["paddy", "dry", "village", "forest", "waste", "sand"]
SymbolId = Literal["paddy", "waste", "pine", "conifer", "broadleaf", "trig"]
CoverId = Literal["forest", "cropland", "built", "water", "other"]

CLASSES: Final[tuple[ClassId, ...]] = ("paddy", "dry", "village", "forest", "waste", "sand")
"""옛 땅 쓰임. 분류기의 출력 차례."""
KINDS: Final[tuple[SymbolId, ...]] = ("paddy", "waste", "pine", "conifer", "broadleaf", "trig")
"""지도 기호. 신경망의 출력 차례."""
PLANTS: Final = KINDS[:5]
"""칸의 특징에 쓰는 식생 기호(삼각점은 쓰지 않는다)."""
COVERS: Final[tuple[CoverId, ...]] = ("forest", "cropland", "built", "water", "other")
"""지금의 땅."""

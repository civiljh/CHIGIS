"""입지 규칙 (ADR-0004): 울산 선사 생활유적 연구의 등급표를 표고·경사·하천 거리에 적용한다.

등급(1–5) 세 개의 합에서 3을 빼고 12로 나눠 0–1로 만든 뒤 백분위로 바꾼다. 경계값은 위쪽 구간에
속하고, 경사 등급의 빈틈(5.7–5.8)은 5.75로 채운다. 생활·생산·기타 유형에만 쓴다.
"""

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

from chigis.risk.errors import RiskInputError
from chigis.risk.params import RULE_FEATURES, RULE_GRADE_MAX, RULE_GRADE_MIN, RuleFeature
from chigis.risk.percentile import percentile_rank

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


def grade_of(feature: RuleFeature, values: NDArray[np.floating]) -> IntArray:
    """피처 값의 등급. 경계값은 위쪽 구간의 등급이다."""
    position = np.searchsorted(np.asarray(feature.edges, dtype=np.float64), values, side="right")
    return np.asarray(np.asarray(feature.grades, dtype=np.int64)[position], dtype=np.int64)


def rule_score(features: Mapping[str, NDArray[np.floating]]) -> FloatArray:
    """`(세 등급의 합 − 3) ÷ 12`. 0(모두 1등급)에서 1(모두 5등급) 사이다."""
    total = np.zeros(next(iter(features.values())).shape, dtype=np.int64)
    for feature in RULE_FEATURES:
        if feature.name not in features:
            raise RiskInputError(f"피처 표에 {feature.name} 열이 없습니다.")
        values = np.asarray(features[feature.name], dtype=np.float64)
        if not np.isfinite(values).all():
            raise RiskInputError(f"{feature.name}에 빈 값이나 무한대가 있습니다.")
        total += grade_of(feature, values)
    count = len(RULE_FEATURES)
    return np.asarray(
        (total - count * RULE_GRADE_MIN) / (count * (RULE_GRADE_MAX - RULE_GRADE_MIN)),
        dtype=np.float64,
    )


def rule_percentile(features: Mapping[str, NDArray[np.floating]]) -> FloatArray:
    """입지 규칙 요소 값(0–100 백분위)."""
    return percentile_rank(rule_score(features))

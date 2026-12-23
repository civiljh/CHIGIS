"""백분위. 모든 요소·유형·종합 점수가 이 함수 하나를 쓴다."""

from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.stats import rankdata

from chigis.risk.errors import RiskComputationError


def percentile_rank(values: NDArray[Any]) -> NDArray[np.float64]:
    """순위 × 100 ÷ 개수. 동점은 평균 순위를 쓰며, 가장 낮은 값이 1번이다.

    값이 하나도 없거나 유한하지 않은 값(NaN, 무한대)이 섞여 있으면 순위를 정할 수 없으므로
    조용히 넘어가지 않고 오류로 멈춘다.
    """
    array = np.asarray(values)
    if array.ndim != 1 or array.size == 0:
        raise RiskComputationError("백분위를 구할 값이 1차원 배열이 아니거나 비어 있습니다.")
    if not np.isfinite(array).all():
        raise RiskComputationError("백분위를 구할 값에 유한하지 않은 값(NaN, 무한대)이 있습니다.")
    ranks = np.asarray(rankdata(array, method="average"), dtype=np.float64)
    return np.asarray(ranks * 100.0 / array.size, dtype=np.float64)

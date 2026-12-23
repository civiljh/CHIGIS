"""데이터 신뢰도 (ADR-0004): 입력 자료의 품질과 비교할 근거만 본다. 위험도와 따로 계산한다.

100점에서 시 전체 감점(조사 이력과 지질·토양 자료가 없음, 과거 지도와 옛길은 계산에 반영하지
않음)과 격자별 감점(산림 비율, 시가지 비율, 분석에 쓴 유산까지의 거리)을 뺀다. 격자별 감점은
0.1점 단위로 반올림한 뒤 빼며, 계산을 0.1점 단위의 정수로 하므로 저장한 감점의 합은
`100 − data_confidence`와 정확히 같다. 감점 폭은 측정값이 아니라 공개된 판단 규칙이다.
"""

from dataclasses import dataclass
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from chigis.risk.errors import OutputCheckError, RiskInputError
from chigis.risk.params import (
    BUILT_POINTS_AT_FULL,
    CITY_DEDUCTIONS,
    CONFIDENCE_START,
    DISTANCE_FREE_M,
    DISTANCE_FULL_M,
    DISTANCE_POINTS_AT_FULL,
    TREE_POINTS_AT_FULL,
)

FloatArray = NDArray[np.float64]
Float32Array = NDArray[np.float32]
IntArray = NDArray[np.int64]

_TENTHS: Final = 10
# 저장한 float32 값이 0.1의 배수에서 벗어나도 되는 오차(0.1점 단위). float32의 정밀도보다 크다.
_TOLERANCE: Final = 1e-3
CITY_POINTS_TOTAL: Final = sum(points for _, _, points in CITY_DEDUCTIONS)


@dataclass(frozen=True, eq=False)
class Confidence:
    """신뢰도와 격자별 감점(점). 시 전체 감점은 모든 격자가 같아 따로 저장하지 않는다."""

    score: Float32Array
    tree: Float32Array
    built: Float32Array
    distance: Float32Array


def distance_points(nearest_m: NDArray[Any]) -> FloatArray:
    """분석에 쓴 유산까지의 거리에 따른 감점(반올림 전).

    `DISTANCE_FREE_M`(1km) 안이면 0점, `DISTANCE_FULL_M`(5km) 밖이면 20점, 그 사이는 비례한다.
    """
    meters = np.asarray(nearest_m, dtype=np.float64)
    ramp = (meters - DISTANCE_FREE_M) / (DISTANCE_FULL_M - DISTANCE_FREE_M)
    return np.asarray(np.clip(ramp, 0.0, 1.0) * DISTANCE_POINTS_AT_FULL, dtype=np.float64)


def _to_tenths(points: FloatArray) -> IntArray:
    """0.1점 단위의 정수로 반올림한다(0.05는 올린다)."""
    return np.asarray(np.floor(points * _TENTHS + 0.5), dtype=np.int64)


def _checked_fraction(values: NDArray[Any], name: str) -> FloatArray:
    fraction = np.asarray(values, dtype=np.float64)
    if not np.isfinite(fraction).all() or fraction.min(initial=0.0) < 0:
        raise RiskInputError(f"{name}에 빈 값이나 음수가 있습니다.")
    if fraction.max(initial=0.0) > 1:
        raise RiskInputError(f"{name}은 0–1 비율이어야 하는데 1보다 큰 값이 있습니다.")
    return fraction


def compute_confidence(
    tree_fraction: NDArray[Any], built_fraction: NDArray[Any], nearest_m: NDArray[Any]
) -> Confidence:
    """격자마다 감점을 구해 신뢰도를 만든다. `nearest_m`은 저장하는 `nearest_site_m`이다."""
    meters = np.asarray(nearest_m, dtype=np.float64)
    if not np.isfinite(meters).all() or meters.min(initial=0.0) < 0:
        raise RiskInputError("가장 가까운 유산까지의 거리에 빈 값이나 음수가 있습니다.")
    tree = _to_tenths(_checked_fraction(tree_fraction, "tree_fraction") * TREE_POINTS_AT_FULL)
    built = _to_tenths(_checked_fraction(built_fraction, "built_fraction") * BUILT_POINTS_AT_FULL)
    distance = _to_tenths(distance_points(meters))
    city = round(CITY_POINTS_TOTAL * _TENTHS)
    score = round(CONFIDENCE_START * _TENTHS) - city - tree - built - distance
    return Confidence(
        score=_stored(score),
        tree=_stored(tree),
        built=_stored(built),
        distance=_stored(distance),
    )


def _stored(tenths: IntArray) -> Float32Array:
    return np.asarray(tenths / _TENTHS, dtype=np.float32)


def check_deductions(confidence: Confidence) -> None:
    """저장할 값으로 시 전체 감점 + 격자별 감점이 `100 − 신뢰도`와 같은지 확인한다."""

    def tenths_of(values: Float32Array) -> IntArray:
        scaled = values.astype(np.float64) * _TENTHS
        rounded = np.rint(scaled)
        if np.any(np.abs(scaled - rounded) > _TOLERANCE):
            raise OutputCheckError("신뢰도나 감점이 0.1점 단위가 아닙니다.")
        return np.asarray(rounded, dtype=np.int64)

    city = round(CITY_POINTS_TOTAL * _TENTHS)
    deducted = (
        city
        + tenths_of(confidence.tree)
        + tenths_of(confidence.built)
        + tenths_of(confidence.distance)
    )
    expected = round(CONFIDENCE_START * _TENTHS) - tenths_of(confidence.score)
    if np.any(deducted != expected):
        count = int(np.count_nonzero(deducted != expected))
        raise OutputCheckError(f"감점의 합이 100 − 신뢰도와 다른 격자가 {count}개 있습니다.")

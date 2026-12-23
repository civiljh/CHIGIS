"""화면과 응답에 보이는 숫자 규칙 (docs/API.md 1장).

- 점수는 소수 첫째 자리까지 **버린다.** 반올림하면 84.96점이 "85.0"으로 보여 등급(보통)과 어긋난다.
- 면적과 거리는 소수 첫째 자리로 **반올림**한다(0.05는 올린다).
- 표시하기 전의 값으로 계산하고, 이 모듈의 함수는 마지막에 한 번만 쓴다.
"""

import math
from collections.abc import Sequence
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Any, Final

import numpy as np

_ONE_DECIMAL: Final = Decimal("0.1")
_TENTH: Final = Decimal(10)

# float32로 저장한 값을 float64로 읽으면 61.3이 61.29999923…이 되고, 이런 값으로 평균을 내도
# 같은 크기의 오차가 남는다. float32가 담는 정밀도(소수 다섯째 자리 안팎)보다 작은 차이는
# 버림에 영향을 주지 않도록 먼저 이 자리로 반올림한다.
_NOISE_DIGITS: Final = 5


def _finite(value: float | np.floating[Any]) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"표시할 값은 유한한 숫자여야 합니다. (받은 값: {number})")
    return number


def _score_decimal(value: float | np.floating[Any]) -> Decimal:
    if isinstance(value, np.float32):
        _finite(value)
        # float32를 정확히 구별하는 가장 짧은 십진 표기. 61.3으로 저장한 값은 61.3이다.
        return Decimal(np.format_float_positional(value, unique=True))
    return Decimal(repr(round(_finite(value), _NOISE_DIGITS)))


def display_score(value: float | np.floating[Any]) -> float:
    """점수를 소수 첫째 자리까지 버린다. 61.3 → 61.3, 84.96 → 84.9, 85 → 85.0.

    - float32 값은 그 값을 구별하는 가장 짧은 십진 표기에서 버린다.
      등급 경계 바로 아래의 값(84.99999)은 85.0으로 올라가지 않는다.
    - 그 밖의 실수(평균처럼 계산한 값)는 소수 다섯째 자리로 반올림한 뒤 버린다.
    - 점수의 범위(0–100)는 검사하지 않는다. 숫자가 아니거나 무한대면 ValueError.
    """
    truncated = _score_decimal(value).quantize(_ONE_DECIMAL, rounding=ROUND_FLOOR)
    return float(truncated) + 0.0  # -0.0이 0.0이 되게 한다


def display_measure(value: float | np.floating[Any]) -> float:
    """면적·거리를 소수 첫째 자리로 반올림한다(0.05는 올린다). 유한한 숫자가 아니면 ValueError."""
    rounded = Decimal(_finite(value)).quantize(_ONE_DECIMAL, rounding=ROUND_HALF_UP)
    return float(rounded) + 0.0


def display_measure_parts(values: Sequence[float], total: float | None = None) -> list[float]:
    """부분 면적들을 소수 첫째 자리로 맞추되, 합이 `display_measure(total)`과 같게 한다.

    따로 반올림하면 등급별 면적의 합이 전체 면적과 0.1 안팎으로 어긋난다. 소수 첫째 자리의
    정수배(0.1단위)로 내린 값에서 모자란 만큼을 소수 부분이 큰 순서(같으면 앞쪽)로 하나씩
    올린다. 면적이 0인 부분은 올리지 않는다. `total`을 주지 않으면 부분의 합을 쓴다.
    """
    exact = [Decimal(_finite(v)) for v in values]
    if any(v < 0 for v in exact):
        raise ValueError("부분 면적은 음수일 수 없습니다.")
    whole = sum(exact, Decimal(0)) if total is None else Decimal(_finite(total))
    total_tenths = int((whole * _TENTH).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    tenths = [v * _TENTH for v in exact]
    floors = [int(t.to_integral_value(rounding=ROUND_FLOOR)) for t in tenths]
    remainder = total_tenths - sum(floors)
    if not 0 <= remainder <= len(values):
        raise ValueError("합계가 부분 면적의 합과 맞지 않습니다.")
    order = sorted(range(len(values)), key=lambda i: (-(tenths[i] - floors[i]), i))
    for index in order[:remainder]:
        floors[index] += 1
    return [value / 10 + 0.0 for value in floors]

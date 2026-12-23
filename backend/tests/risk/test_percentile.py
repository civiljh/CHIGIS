"""백분위: 동점은 평균 순위, 순위 × 100 ÷ 개수."""

import numpy as np
import pytest

from chigis.risk.errors import RiskComputationError
from chigis.risk.percentile import percentile_rank


def test_ties_use_the_average_rank() -> None:
    # 순위: 1, 2.5, 2.5, 4 → 25, 62.5, 62.5, 100
    result = percentile_rank(np.array([1.0, 2.0, 2.0, 3.0]))

    assert result.tolist() == [25.0, 62.5, 62.5, 100.0]


def test_all_equal_values_share_the_middle_rank() -> None:
    # 순위가 모두 (1+2+3+4)/4 = 2.5 → 62.5
    assert percentile_rank(np.full(4, 7.0)).tolist() == [62.5] * 4


def test_order_of_input_does_not_matter() -> None:
    result = percentile_rank(np.array([30.0, 10.0, 20.0, 40.0, 50.0]))

    assert result.tolist() == [60.0, 20.0, 40.0, 80.0, 100.0]


def test_lowest_value_is_never_zero_and_highest_is_one_hundred() -> None:
    result = percentile_rank(np.arange(8, dtype=np.float64))

    assert result.min() == pytest.approx(100 / 8)
    assert result.max() == 100.0


def test_float32_input_keeps_its_ties() -> None:
    values = np.array([0.1, 0.1, 0.3], dtype=np.float32)

    assert percentile_rank(values).tolist() == pytest.approx([100 * 1.5 / 3, 100 * 1.5 / 3, 100.0])


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_non_finite_values_stop_the_calculation(bad: float) -> None:
    with pytest.raises(RiskComputationError, match="유한하지 않은"):
        percentile_rank(np.array([1.0, bad, 3.0]))


def test_empty_and_multidimensional_input_are_rejected() -> None:
    with pytest.raises(RiskComputationError):
        percentile_rank(np.array([], dtype=np.float64))
    with pytest.raises(RiskComputationError):
        percentile_rank(np.ones((2, 2)))

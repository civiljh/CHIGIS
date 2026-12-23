"""입지 규칙: 등급표(울산 선사 생활유적 연구)의 경계와 0–1 점수."""

import numpy as np
import pytest

from chigis.risk.errors import RiskInputError
from chigis.risk.params import RULE_FEATURES
from chigis.risk.rules import grade_of, rule_percentile, rule_score

ELEVATION, SLOPE, WATER = RULE_FEATURES


def features(
    elevation: list[float], slope: list[float], water: list[float]
) -> dict[str, np.ndarray]:
    return {
        "elevation_m": np.array(elevation),
        "slope_deg": np.array(slope),
        "dist_water_m": np.array(water),
    }


def test_elevation_grades_and_boundaries() -> None:
    values = np.array([0.0, 37.39, 37.4, 76.9, 77.0, 125.9, 126.0, 193.8, 193.9, 900.0])

    assert grade_of(ELEVATION, values).tolist() == [5, 5, 4, 4, 3, 3, 2, 2, 1, 1]


def test_slope_grade_order_is_not_monotonic_and_the_gap_is_filled_at_575() -> None:
    values = np.array([0.0, 5.74, 5.75, 9.99, 10.0, 15.59, 15.6, 26.49, 26.5, 40.0])

    assert grade_of(SLOPE, values).tolist() == [4, 4, 5, 5, 3, 3, 2, 2, 1, 1]


def test_water_distance_grades_and_boundaries() -> None:
    values = np.array([0.0, 106.0, 106.1, 286.2, 286.3, 572.6, 572.7, 1134.6, 1134.7, 3000.0])

    assert grade_of(WATER, values).tolist() == [5, 5, 4, 4, 3, 3, 2, 2, 1, 1]


def test_score_is_the_grade_sum_scaled_to_zero_one() -> None:
    # (5,5,5) → 1, (1,1,1) → 0, (3,3,3) → 0.5, (5,4,1) → (10−3)/12
    result = rule_score(features([10, 500, 100, 10], [7, 30, 12, 0], [10, 2000, 400, 2000]))

    assert result.tolist() == pytest.approx([1.0, 0.0, 0.5, 7 / 12])


def test_missing_or_non_finite_features_stop_the_calculation() -> None:
    incomplete = features([1.0], [1.0], [1.0])
    del incomplete["dist_water_m"]
    with pytest.raises(RiskInputError, match="dist_water_m"):
        rule_score(incomplete)
    with pytest.raises(RiskInputError, match="slope_deg"):
        rule_score(features([1.0], [np.inf], [1.0]))


def test_rule_percentile_ranks_the_scores() -> None:
    result = rule_percentile(features([10, 500, 100], [7, 30, 12], [10, 2000, 400]))

    assert result.tolist() == pytest.approx([100.0, 100 / 3, 200 / 3])

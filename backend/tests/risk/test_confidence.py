"""데이터 신뢰도: 감점(손계산), 0.1점 반올림, 감점 합과의 일치."""

from dataclasses import replace

import numpy as np
import pytest

from chigis.risk.confidence import (
    CITY_POINTS_TOTAL,
    check_deductions,
    compute_confidence,
    distance_points,
)
from chigis.risk.errors import OutputCheckError, RiskInputError
from chigis.risk.levels import CONFIDENCE, levels_of


def test_city_deductions_add_up_to_thirty_points() -> None:
    assert pytest.approx(30.0) == CITY_POINTS_TOTAL


def test_distance_points_ramp_between_one_and_five_kilometres() -> None:
    meters = np.array([0.0, 999.0, 1000.0, 3000.0, 4999.0, 5000.0, 9000.0])

    assert distance_points(meters).tolist() == pytest.approx([0, 0, 0, 10, 19.995, 20, 20])


def test_confidence_by_hand() -> None:
    result = compute_confidence(
        tree_fraction=np.array([0.5, 0.0, 1.0, 0.0]),
        built_fraction=np.array([0.3, 0.0, 0.0, 1.0]),
        nearest_m=np.array([3000.0, 0.0, 9000.0, 500.0], dtype=np.float32),
    )

    assert result.tree.tolist() == [10.0, 0.0, 20.0, 0.0]
    assert result.built.tolist() == [3.0, 0.0, 0.0, 10.0]
    assert result.distance.tolist() == [10.0, 0.0, 20.0, 0.0]
    assert result.score.tolist() == [47.0, 70.0, 30.0, 60.0]
    assert result.score.dtype == np.float32
    check_deductions(result)


def test_cell_deductions_are_rounded_to_tenths_before_they_are_subtracted() -> None:
    # 산림 0.29 → 5.8(float32로도), 거리 1,010m → 0.05 → 올림 0.1, 1,009m → 0.045 → 0.0
    result = compute_confidence(
        tree_fraction=np.array([0.29, 0.01], dtype=np.float32),
        built_fraction=np.array([0.07, 0.0], dtype=np.float32),
        nearest_m=np.array([1010.0, 1009.0], dtype=np.float32),
    )

    assert result.tree.tolist() == pytest.approx([5.8, 0.2])
    assert result.built.tolist() == pytest.approx([0.7, 0.0])
    assert result.distance.tolist() == pytest.approx([0.1, 0.0])
    assert result.score.tolist() == pytest.approx([63.4, 69.8])
    check_deductions(result)


def test_level_boundary_is_exact_on_stored_values() -> None:
    result = compute_confidence(
        tree_fraction=np.array([0.5, 0.5]),
        built_fraction=np.array([0.0, 0.0]),
        nearest_m=np.array([1000.0, 1020.0]),
    )

    assert result.score.tolist() == pytest.approx([60.0, 59.9])
    assert levels_of(result.score, CONFIDENCE.bounds).tolist() == [4, 3]


@pytest.mark.parametrize("name", ["tree_fraction", "built_fraction"])
def test_fractions_outside_zero_to_one_are_rejected(name: str) -> None:
    values = {"tree_fraction": np.zeros(2), "built_fraction": np.zeros(2)}
    for bad in (1.5, -0.1, np.nan):
        values[name] = np.array([0.0, bad])
        with pytest.raises(RiskInputError, match=name):
            compute_confidence(**values, nearest_m=np.zeros(2))


def test_a_stored_value_that_does_not_add_up_is_caught_before_saving() -> None:
    result = compute_confidence(np.zeros(2), np.zeros(2), np.array([3000.0, 0.0]))
    wrong_score = result.score.copy()
    wrong_score[0] += 0.1
    off_grid = result.tree.copy()
    off_grid[1] = 0.05

    with pytest.raises(OutputCheckError, match="1개"):
        check_deductions(replace(result, score=wrong_score))
    with pytest.raises(OutputCheckError, match="점 단위가 아닙니다"):
        check_deductions(replace(result, tree=off_grid))

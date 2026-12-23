"""세 지표의 등급 경계는 위 등급에 속하고, 등급은 저장하는 float32 값으로 나눈다."""

import itertools

import numpy as np
import pytest

from chigis.risk import levels


def test_boundaries_belong_to_the_higher_level() -> None:
    scores = np.array(
        [0.0, 34.9, 35.0, 64.9, 65.0, 84.9, 85.0, 94.9, 95.0, 100.0], dtype=np.float32
    )

    assert levels.levels_of(scores, levels.RISK.bounds).tolist() == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]


@pytest.mark.parametrize("metric", [levels.CONFIDENCE, levels.UNCERTAINTY])
def test_other_metrics_use_their_own_boundaries(metric: levels.Metric) -> None:
    low, second, third, high = metric.bounds
    probes = np.array(
        [low - 0.1, low, second - 0.1, second, third - 0.1, third, high - 0.1, high, 99.0, 100.0],
        dtype=np.float32,
    )

    assert levels.levels_of(probes, metric.bounds).tolist() == [1, 2, 2, 3, 3, 4, 4, 5, 5, 5]


def test_level_is_decided_by_the_stored_float32_value() -> None:
    # float64로는 85보다 작지만 float32로 저장하면 85.0이 된다. 저장한 값으로 등급을 나눈다.
    almost = 84.999_999_9
    stored = levels.to_stored_score(np.array([almost]))

    assert almost < 85.0
    assert stored[0] == np.float32(85.0)
    assert levels.levels_of(stored, levels.RISK.bounds).tolist() == [4]
    assert levels.level_of(float(stored[0]), levels.RISK.bounds) == 4


def test_levels_have_the_expected_dtype_and_range() -> None:
    result = levels.levels_of(np.linspace(0, 100, 101, dtype=np.float32), levels.RISK.bounds)

    assert result.dtype == np.int8
    assert set(result.tolist()) == {1, 2, 3, 4, 5}


@pytest.mark.parametrize("metric", levels.METRICS)
def test_classes_cover_zero_to_one_hundred_with_five_levels(metric: levels.Metric) -> None:
    classes = levels.classes(metric)

    assert [c["level"] for c in classes] == [1, 2, 3, 4, 5]
    assert [c["label"] for c in classes] == list(levels.LEVEL_LABELS)
    assert classes[0]["min"] == 0.0
    assert classes[-1]["max"] == 100.0
    for lower, upper in itertools.pairwise(classes):
        assert lower["max"] == upper["min"]


def test_boundaries_match_the_design_document() -> None:
    assert levels.RISK.bounds == (35.0, 65.0, 85.0, 95.0)
    assert levels.CONFIDENCE.bounds == (20.0, 40.0, 60.0, 80.0)
    assert levels.UNCERTAINTY.bounds == (5.0, 10.0, 20.0, 30.0)


def test_three_metrics_use_different_columns() -> None:
    columns = [m.column for m in levels.METRICS] + [m.level_column for m in levels.METRICS]

    assert len(set(columns)) == 6

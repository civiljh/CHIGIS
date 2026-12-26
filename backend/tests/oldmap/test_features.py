"""특징의 차례와 값."""

import numpy as np
import pytest

from chigis.oldmap import features
from chigis.oldmap.codes import KINDS

LIMITS = features.THRESHOLDS


def test_symbol_features_hold_five_values_per_plant_in_order() -> None:
    found = np.array(
        [
            [KINDS.index("paddy"), 100, 100, 0.9],
            [KINDS.index("conifer"), 100, 140, 0.2],  # 문턱 0.25 아래
            [KINDS.index("conifer"), 100, 160, 0.9],
            [KINDS.index("trig"), 100, 110, 0.9],  # 삼각점은 쓰지 않는다
        ]
    )

    out = features.symbol_features(found, LIMITS, np.array([[100.0, 110.0]]))

    assert out.shape == (1, 25)
    assert out.dtype == np.float32
    one = np.log(2)
    assert out[0, :5] == pytest.approx([np.exp(-10 / 40), np.exp(-10 / 15), one, one, one])
    assert out[0, 15:20] == pytest.approx([np.exp(-50 / 40), np.exp(-50 / 15), 0, one, one])
    assert not out[0, 5:15].any()
    assert not out[0, 20:].any()


def test_thresholds_belong_to_the_kind() -> None:
    found = np.array([[k, 0, 0, 0.3] for k in range(6)], dtype=np.float64)

    assert features.at_threshold(found, LIMITS).tolist() == [
        False,
        False,
        True,
        True,
        False,
        False,
    ]


def test_middle_features_pass_through_half_precision() -> None:
    out = features.middle_features(np.array([[1.0001, -3.0]], dtype=np.float32))

    assert out.tolist() == [[pytest.approx(np.log(2), abs=1e-7), 0]]


def test_terrain_takes_logs_of_height_and_distances_and_fills_blanks() -> None:
    values = np.array([[np.e - 1, 5, 7, -2, np.nan, np.e**2 - 1]], dtype=np.float32)
    below_sea = np.array([[-5, 0, 0, 0, 0, 0]], dtype=np.float32)

    assert features.terrain_features(values)[0] == pytest.approx([1, 5, 7, -2, 0, 2], abs=1e-6)
    assert features.terrain_features(below_sea)[0, 0] == 0


def test_the_matrix_is_middle_then_symbols_then_grain_then_terrain() -> None:
    parts = [np.full((1, n), v, dtype=np.float32) for n, v in ((4, 1), (25, 2), (4, 3), (6, 4))]

    matrix = features.feature_matrix(*parts)

    assert matrix.tolist() == [[1] * 4 + [2] * 25 + [3] * 4 + [4] * 6]

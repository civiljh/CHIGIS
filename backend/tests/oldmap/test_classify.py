"""칸 분류기와 둘레 여덟 칸."""

import numpy as np
import pytest

from chigis.oldmap import classify
from chigis.oldmap.assets import Classifier


def _classifier(**changes: object) -> Classifier:
    coef = np.zeros((6, 2), dtype=np.float32)
    coef[1, 0] = np.log(3)
    values: dict[str, object] = {
        "coef": coef,
        "intercept": np.zeros(6),
        "mean": np.array([1, 0], dtype=np.float32),
        "std": np.array([2, 1], dtype=np.float32),
        "weight": np.array([0.5, 1], dtype=np.float32),
        "prior": np.array([1, 4, 1, 1, 1, 1]) / 9,
        "prior_power": 0.5,
        "neighbour": 0.3,
        "levels": (0.5, 0.7),
    }
    return Classifier(**(values | changes))  # type: ignore[arg-type]


def test_own_scores_standardise_then_weigh_by_the_class_share() -> None:
    # 표준화한 첫 특징은 (5 − 1) / 2 × 0.5 = 1이다.
    scores = classify.own_scores(_classifier(), np.array([[5, 7]], dtype=np.float32))

    assert scores[0] == pytest.approx(np.array([1, 6, 1, 1, 1, 1]) / 11)


def _grid() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """3×3 칸. 북동쪽 끝(8번)은 옛 지도가 없다."""
    north, east = np.divmod(np.arange(9), 3)
    inside = np.arange(9) != 8
    return east * 100 + 5000, north * 100 + 7000, inside


def test_neighbours_go_from_south_west_eastwards_with_the_cell_in_the_middle() -> None:
    easting, northing, inside = _grid()

    around = classify.neighbour_cells(easting, northing, inside)

    assert around.shape == (8, 9)
    assert around[4].tolist() == [0, 1, 2, 3, 4, 5, 6, 7, -1]
    assert around[0].tolist() == [-1, -1, -1, -1, 0, 1, -1, 3, 4]


def test_smoothing_mixes_in_the_mean_of_the_cells_around() -> None:
    easting, northing, inside = _grid()
    own = np.eye(6)[np.arange(9) % 6]

    out = classify.smooth(_classifier(), own, easting, northing, inside)

    others = own[[0, 1, 2, 3, 5, 6, 7]].mean(axis=0)
    assert out[4] == pytest.approx(0.7 * own[4] + 0.3 * others)
    assert not out[8].any()


def test_a_cell_with_nothing_around_keeps_only_its_own_share() -> None:
    one = np.array([100]), np.array([200])
    own = np.eye(6)[[2]]

    out = classify.smooth(_classifier(), own, *one, np.array([True]))

    assert out[0] == pytest.approx(0.7 * own[0])


def test_cells_without_an_old_map_get_no_value() -> None:
    easting, northing, inside = _grid()
    matrix = np.zeros((9, 2), dtype=np.float32)

    final = classify.classify_cells(_classifier(), matrix, easting, northing, inside)

    assert final.dtype == np.float32
    assert final[inside].sum(axis=1) == pytest.approx(1)
    assert not final[8].any()


def test_levels_compare_the_largest_value_in_double_precision() -> None:
    final = np.zeros((5, 6), dtype=np.float32)
    final[:, 2] = [0.49, 0.5, 0.69, 0.7, 0.71]

    classes, levels = classify.classes_and_levels(final, (0.5, 0.7))

    assert classes.tolist() == [2] * 5
    # float32의 0.7은 0.7보다 조금 작아 보통이다.
    assert levels.tolist() == [1, 2, 2, 2, 3]

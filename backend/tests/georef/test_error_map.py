"""오차 지도: 2km 안의 기준점만 가우스로 평균하고, 없으면 모름이다."""

import numpy as np
import pytest
from shapely.geometry import box

from chigis.georef import corners
from chigis.georef.error_map import (
    CELL_M,
    cell_origins,
    drawn_cells,
    error_cells,
    weighted_means,
)
from tests.georef.support import make_sheet


def test_a_cell_2100m_from_every_point_is_unknown_and_1900m_has_a_value() -> None:
    centers = np.array([[0.0, 0.0], [4000.0, 0.0]])
    positions = np.array([[1900.0, 0.0], [6100.0, 0.0]])

    means = weighted_means(centers, positions, np.array([[10.0, 7.0], [99.0, 99.0]]))

    assert means[0].tolist() == pytest.approx([10.0, 7.0])
    assert np.isnan(means[1]).all()


def test_the_point_at_exactly_2km_still_counts() -> None:
    means = weighted_means(
        np.array([[0.0, 0.0]]), np.array([[2000.0, 0.0]]), np.array([[5.0, 5.0]])
    )

    assert means[0].tolist() == pytest.approx([5.0, 5.0])


def test_near_points_weigh_more_with_a_1km_gaussian() -> None:
    means = weighted_means(
        np.array([[0.0, 0.0]]),
        np.array([[0.0, 0.0], [1000.0, 0.0]]),
        np.array([[10.0, 10.0], [20.0, 20.0]]),
    )

    weight = np.exp(-0.5)
    assert means[0, 0] == pytest.approx((10 + 20 * weight) / (1 + weight))


def test_cells_have_1km_sides_and_their_centers_are_inside_the_city() -> None:
    city = box(1_100_300, 1_700_600, 1_103_400, 1_702_300)

    origins = cell_origins(city)

    assert np.all(origins % CELL_M == 0)
    # 북쪽 줄부터, 서쪽부터. 중심(x+500, y+500)이 상자 안인 칸만.
    assert origins.tolist() == [
        [1_100_000, 1_701_000],
        [1_101_000, 1_701_000],
        [1_102_000, 1_701_000],
    ]


def test_only_cells_where_the_old_map_is_drawn_are_kept() -> None:
    sheet = make_sheet("aa000aa0001", 2000, 2000)
    [[east, north]] = corners.to_ground(sheet, np.array([[1100.0, 1100.0]])).tolist()
    center = np.floor_divide([east, north], CELL_M) * CELL_M
    far = center + np.array([30_000, 0])

    assert drawn_cells((sheet,), np.vstack([center, far])).tolist() == [True, False]


def test_a_cell_lists_its_corners_from_the_northwest_and_rounds_the_values() -> None:
    sheet = make_sheet("aa000aa0001", 2000, 2000)
    [[east, north]] = corners.to_ground(sheet, np.array([[1100.0, 1100.0]])).tolist()
    west, south = np.floor_divide([east, north], CELL_M) * CELL_M
    city = box(west + 1, south + 1, west + CELL_M - 1, south + CELL_M - 1)
    positions = np.array([[west + 500, south + 500], [west + 500, south + 500]])

    [cell] = error_cells(city, (sheet,), positions, np.array([31.6, 31.8]), np.array([5.2, 5.4]))

    assert (cell.now_m, cell.trial_m) == (32, 5)
    northwest, northeast, southeast, southwest = cell.corners
    assert northwest[1] > southwest[1]
    assert northeast[0] > northwest[0]
    assert southeast[1] == pytest.approx(southwest[1], abs=1e-3)
    assert all(round(value, 7) == value for corner in cell.corners for value in corner)


def test_no_points_give_unknown_cells() -> None:
    sheet = make_sheet("aa000aa0001", 2000, 2000)
    [[east, north]] = corners.to_ground(sheet, np.array([[1100.0, 1100.0]])).tolist()
    west, south = np.floor_divide([east, north], CELL_M) * CELL_M
    city = box(west + 1, south + 1, west + CELL_M - 1, south + CELL_M - 1)

    [cell] = error_cells(city, (sheet,), np.empty((0, 2)), np.empty(0), np.empty(0))

    assert (cell.now_m, cell.trial_m) == (None, None)

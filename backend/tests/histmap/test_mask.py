"""시 경계와 바다를 뺀 그리기 범위."""

import numpy as np
import pytest
from numpy.typing import NDArray
from shapely.geometry import Point, box
from shapely.geometry.base import BaseGeometry

from chigis.histmap.mask import COAST_M, sea_cells, to_mercator, visible_region

E0, N0 = 1_150_000, 1_760_000


Cells = tuple[NDArray[np.int64], NDArray[np.int64]]


def cells(columns: range, rows: range) -> Cells:
    easting, northing = np.meshgrid(E0 + 100 * np.array(columns), N0 + 100 * np.array(rows))
    return easting.ravel().astype(np.int64), northing.ravel().astype(np.int64)


def join(*parts: Cells) -> Cells:
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def test_the_sea_is_the_largest_group_of_touching_water_cells() -> None:
    sea = cells(range(20, 30), range(0, 20))  # 200칸
    corner = cells(range(30, 31), range(20, 21))  # 대각선으로만 닿은 1칸
    reservoir = cells(range(5, 8), range(5, 8))
    easting, northing = join(reservoir, sea, corner)

    found = sea_cells(easting, northing)

    assert found.sum() == 201
    assert not found[:9].any()
    assert found[-1]


def test_no_excluded_cells_means_no_sea() -> None:
    empty = np.zeros(0, dtype=np.int64)

    assert sea_cells(empty, empty).size == 0


@pytest.fixture
def region() -> BaseGeometry:
    # 3km×2km 시 경계. 동쪽 1km는 바다이고 경계는 바다 위로도 0.5km 나가 있다.
    city = box(E0, N0, E0 + 3_500, N0 + 2_000)
    reservoir = cells(range(5, 8), range(5, 8))
    water = join(cells(range(20, 30), range(0, 20)), reservoir)
    land_e, land_n = cells(range(0, 20), range(0, 20))
    keep = ~(
        (land_e >= E0 + 500) & (land_e < E0 + 800) & (land_n >= N0 + 500) & (land_n < N0 + 800)
    )
    return visible_region(city, land_e[keep], land_n[keep], *water)


def test_the_coast_is_kept_for_150_metres_and_the_rest_of_the_sea_is_cut(
    region: BaseGeometry,
) -> None:
    shore = E0 + 2_000

    assert region.contains(Point(shore + COAST_M - 1, N0 + 1_000))
    assert not region.contains(Point(shore + COAST_M + 1, N0 + 1_000))
    assert not region.contains(Point(E0 + 3_200, N0 + 1_000))


def test_no_strip_is_left_along_the_boundary_offshore(
    region: BaseGeometry,
) -> None:
    # 바다로 나간 경계선 바로 안쪽(육지에서 150m보다 먼 곳)은 남지 않는다.
    assert not region.contains(Point(E0 + 2_500, N0 + 1_999))
    assert not region.contains(Point(E0 + 3_499, N0 + 1_000))


def test_reservoirs_stay_and_the_city_boundary_cuts(
    region: BaseGeometry,
) -> None:
    assert region.contains(Point(E0 + 650, N0 + 650))
    assert region.contains(Point(E0 + 1, N0 + 1))
    assert not region.contains(Point(E0 - 1, N0 + 1_000))
    assert not region.contains(Point(E0 + 1_000, N0 + 2_001))


def test_every_land_cell_stays_visible(
    region: BaseGeometry,
) -> None:
    land_e, land_n = cells(range(0, 20), range(0, 20))

    assert all(
        region.covers(box(e, n, e + 100, n + 100)) for e, n in zip(land_e, land_n, strict=True)
    )


def test_the_region_is_moved_to_screen_coordinates_in_short_edges(
    region: BaseGeometry,
) -> None:
    moved = to_mercator(region)

    west, south, east, north = moved.bounds
    assert 14_350_000 < west < 14_400_000
    assert 4_200_000 < south < 4_400_000
    assert east - west == pytest.approx(2_150 / np.cos(np.radians(35.84)), rel=0.02)
    assert north - south == pytest.approx(2_000 / np.cos(np.radians(35.84)), rel=0.03)

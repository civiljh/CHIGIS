"""지번 이웃, 예상 오차표, 띠, 범위, OSM 번지 비교. 모두 지어낸 값이다."""

import numpy as np
import pytest
from shapely.geometry import box

from chigis.address.areas import AreaError, town_areas
from chigis.address.calibration import band, error_table, expected_error, hidden_bands
from chigis.address.independent import Given, compare_houses
from chigis.address.lot_neighbors import LotId, LotNeighbours
from chigis.address.records import HouseRow, Key
from chigis.geo.crs import lonlat_to_analysis

ROAD, OTHER = "471300000001", "471300000002"
TOWN = "4713010100"


def key(road: str, main: int) -> Key:
    return Key(road, 0, main, 0)


def test_the_three_nearest_lots_give_the_middle_and_the_spread() -> None:
    lots = {
        key(ROAD, 1): LotId(TOWN, 0, 10, 0),
        key(ROAD, 2): LotId(TOWN, 0, 11, 0),
        key(ROAD, 3): LotId(TOWN, 0, 12, 0),
        key(OTHER, 4): LotId(TOWN, 0, 40, 0),
        key(ROAD, 5): LotId(TOWN, 1, 10, 0),
    }
    xy = {k: np.array([float(k.main) * 100, 0.0]) for k in lots}
    neighbours = LotNeighbours(xy, lots)

    near = neighbours.near(LotId(TOWN, 0, 10, 0), None)

    assert near is not None
    assert tuple(near.xy) == (200.0, 0.0)
    assert near.gap == 0
    assert near.scatter == 100
    other = neighbours.near(LotId(TOWN, 0, 10, 0), ROAD)
    assert other is not None
    assert (tuple(other.xy), other.gap) == ((400.0, 0.0), 30)
    assert neighbours.near(LotId(TOWN, 1, 10, 0), ROAD) is None
    assert neighbours.near(LotId("4713099999", 0, 10, 0), None) is None


def test_a_cell_needs_thirty_different_addresses() -> None:
    rows = [(("same", 1), float(i), i % 29) for i in range(60)]
    assert error_table(rows) == {}

    rows.append((("same", 2), 100.0, 99))
    table = error_table(rows)

    assert set(table) == {("same",)}


def test_missing_cells_fall_back_to_wider_ones() -> None:
    rows = [(("shape", 0, i % 2), float(i), i) for i in range(100)]
    table = error_table(rows)

    assert table[("shape", 0, 0)] == pytest.approx(np.percentile(range(0, 100, 2), 90))
    assert expected_error(table, ("shape", 0, 5)) == table[("shape", 0)]
    assert expected_error(table, ("shape", 1, 0)) == table[("shape",)]
    assert expected_error(table, ("lot", 0)) == float("inf")


@pytest.mark.parametrize(
    ("expected", "within"),
    [(0.0, 150), (90.0, 150), (90.01, 300), (240.0, 300), (440.0, 500), (440.01, None)],
)
def test_bands_add_sixty_metres_and_stop_at_five_hundred(
    expected: float, within: int | None
) -> None:
    assert band(expected) == within


def test_hidden_bands_count_the_trials_inside() -> None:
    bands = hidden_bands([(10.0, 100.0), (10.0, 200.0), (300.0, 100.0), (float("inf"), 0.0)])

    assert [(b.within_m, b.size, b.inside, b.inside_percent) for b in bands] == [
        (150, 2, 1, 50.0),
        (300, 0, 0, None),
        (500, 1, 1, 100.0),
    ]


def test_a_town_with_five_known_places_gets_its_own_box() -> None:
    towns = {"A": ("가상읍", "가상리"), "B": ("가상읍", "나상리"), "C": ("가상동", "")}
    town_of = {key(ROAD, n): "A" for n in range(5)}
    town_of |= {key(ROAD, 10): "B", key(ROAD, 11): "C"}
    positions = {key(ROAD, n): np.array([n * 10.0, n * 1.0]) for n in (0, 1, 2, 3, 4, 10)}

    with pytest.raises(AreaError, match="가상동"):
        town_areas(positions, town_of, towns)

    positions[key(ROAD, 11)] = np.array([0.0, 0.0])
    areas = town_areas(positions, town_of, towns)

    assert (areas["A"].kind, areas["A"].name) == ("town", "가상읍 가상리")
    assert list(areas["A"].box) == [0, 0, 40, 4]
    assert (areas["B"].kind, areas["B"].name) == ("district", "가상읍")
    assert list(areas["B"].box) == [0, 0, 100, 10]
    assert (areas["C"].kind, areas["C"].name) == ("district", "가상동")


def test_house_numbers_are_compared_with_the_places_given() -> None:
    city = box(1_140_000, 1_750_000, 1_170_000, 1_780_000)
    here = np.array(lonlat_to_analysis(129.2, 35.84))
    houses = [
        HouseRow(ROAD, 1, 0, 129.2, 35.84),
        HouseRow(ROAD, 1, 0, 129.2, 35.84),
        HouseRow(ROAD, 2, 0, 129.2, 35.84),
        HouseRow(ROAD, 3, 0, 129.9, 35.84),  # 시 밖
        HouseRow(ROAD, 9, 0, 129.2, 35.84),  # 주소 목록에 없다
    ]
    addresses = {key(ROAD, n): None for n in (1, 2, 3)}
    given = {
        key(ROAD, 1): Given("building", 100, here + np.array([30.0, 40.0])),
        key(ROAD, 3): Given("estimate", 150, here),
    }

    groups = compare_houses(houses, addresses, given, city)

    assert [(g.source, g.within_m, g.size, g.inside_count, g.median_m) for g in groups] == [
        ("building", 100, 1, 1, 50),
        ("estimate", 150, 0, 0, None),
        ("estimate", 300, 0, 0, None),
        ("estimate", 500, 0, 0, None),
    ]
    assert compare_houses([], addresses, given, city)[0].size == 0

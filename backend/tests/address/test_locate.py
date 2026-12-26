"""자리 어림: 후보 고르기, 동·리 확인, 시 경계, 아는 번호가 없는 도로의 방향.

오차표를 직접 정해 고르는 쪽만 본다. 도로·동·번호는 지어낸 것이다.
"""

import numpy as np
import pytest

from chigis.address.locate import NO_METHOD, LocateInput, _Locator, locate
from chigis.address.lot_neighbors import LotNeighbours
from chigis.address.records import AddressRow, BuildingRow, Key, RoadLine
from chigis.address.roads import FloatArray
from chigis.geo.crs import lonlat_to_analysis
from tests.address import support


def address(road: str, main: int, lot: int, town: str = support.DONG) -> AddressRow:
    return AddressRow(road, 0, main, 0, town, 0, lot, 0, "00000", "")


def building(road: str, main: int, meters: float, north: float = 10) -> BuildingRow:
    return BuildingRow(road, 0, main, 0, *support.on_a(meters, north), 1)


def key(road: str, main: int) -> Key:
    return Key(road, 0, main, 0)


def xy(meters: float, north: float = 0.0) -> FloatArray:
    return np.array(lonlat_to_analysis(*support.on_a(meters, north)))


def locator(
    addresses: list[AddressRow],
    buildings: list[BuildingRow],
    lines: list[RoadLine] | None = None,
) -> _Locator:
    return _Locator(
        LocateInput(
            sorted(addresses, key=lambda row: row.key),
            sorted(buildings, key=lambda row: row.key),
            support.NAMES,
            support.LINES if lines is None else lines,
            support.city_box(),
        )
    )


def distance(a: FloatArray, b: FloatArray) -> float:
    return float(np.hypot(*(a - b)))


def test_the_candidate_with_the_smaller_expected_error_wins() -> None:
    addresses = [address(support.A, n, n) for n in (10, 20, 30)]
    addresses += [address(support.C, n, 20 + n) for n in (1, 2, 3)]
    found = locator(addresses, [building(support.A, 10, 100), building(support.A, 30, 300)])
    lots = LotNeighbours({key(support.C, n): xy(500, 300) for n in (1, 2, 3)}, found.lot_of)
    target = key(support.A, 20)

    road = found.estimate(target, {("shape",): 100.0, ("lot",): 300.0}, lots, {})
    lot = found.estimate(target, {("shape",): 300.0, ("lot",): 100.0}, lots, {})
    nothing = found.estimate(target, {}, lots, {})

    assert (road.method, road.expected) == ("shape", 100.0)
    assert road.xy is not None
    assert distance(road.xy, xy(200)) < 10
    assert (lot.method, lot.expected) == ("lot", 100.0)
    assert lot.xy is not None
    assert distance(lot.xy, xy(500, 300)) < 1
    assert (nothing.method, nothing.xy, nothing.expected) == (NO_METHOD, None, float("inf"))


@pytest.mark.parametrize(
    ("known", "meters", "method"),
    [
        (5, 5000.0, NO_METHOD),  # 아는 곳 다섯에서 2km보다 멀다
        (5, 1900.0, "lot"),
        (4, 5000.0, "lot"),  # 아는 곳이 적으면 따지지 않는다
    ],
)
def test_a_candidate_far_from_its_town_is_not_used(known: int, meters: float, method: str) -> None:
    buildings = [building(support.A, 2 * n, 20 * n) for n in range(1, known + 1)]
    addresses = [address(support.A, b.main, b.main) for b in buildings]
    addresses += [address(support.C, n, 100 + n) for n in (1, 2, 3)]
    found = locator(addresses, buildings)
    lots = LotNeighbours({key(support.C, n): xy(meters) for n in (2, 3)}, found.lot_of)

    estimate = found.estimate(key(support.C, 1), {("lot",): 50.0}, lots, {})

    assert estimate.method == method


def test_a_candidate_outside_the_city_is_not_used() -> None:
    found = locator([address(support.C, n, n) for n in (1, 2, 3)], [])
    outside = np.array(lonlat_to_analysis(130.0, 36.5))
    lots = LotNeighbours({key(support.C, n): outside for n in (2, 3)}, found.lot_of)

    estimate = found.estimate(key(support.C, 1), {("lot",): 50.0}, lots, {})

    assert (estimate.method, estimate.xy) == (NO_METHOD, None)


def ends(found: _Locator, code: str, lots: LotNeighbours) -> tuple[FloatArray, FloatArray, str]:
    line, evidence = found.direction(code, lots, hide=False)
    return line.at(1)[0], line.at(40)[0], evidence


@pytest.mark.parametrize("reverse", [False, True])
def test_a_side_road_starts_where_it_leaves_the_main_road(reverse: bool) -> None:
    points = [support.on_b(0), support.on_b(200)]
    lines = [*support.LINES[:2], RoadLine(3, "시험로30번길", points[::-1] if reverse else points)]
    found = locator(
        [address(support.A, 30, 1), address(support.B, 1, 2)],
        [building(support.A, 30, 300)],
        lines,
    )
    first, later, evidence = ends(found, support.B, LotNeighbours({}, found.lot_of))

    assert evidence == "start"
    assert first[1] < later[1]  # 큰 도로(남쪽 끝)에서 멀어진다


def test_a_branch_point_far_from_the_road_is_weaker_evidence() -> None:
    lines = [
        *support.LINES[:2],
        RoadLine(3, "시험로30번길", [support.on_b(500), support.on_b(700)]),
    ]
    addresses = [address(support.A, 30, 1), address(support.B, 1, 2)]
    found = locator(addresses, [building(support.A, 30, 300)], lines)

    assert ends(found, support.B, LotNeighbours({}, found.lot_of))[2] == "start-far"


NUMBERS = (3, 8, 13, 18, 23, 28, 33, 38)


def lot_world(donors: dict[int, float], offset: int = 0) -> tuple[_Locator, LotNeighbours]:
    """시험남로(아는 번호 없음)의 n번은 n번 지번이다. `donors[n]`m에 (n + offset)번 지번이 있다."""
    addresses = [address(support.D, n, n) for n in NUMBERS]
    addresses += [address(support.C, n, n + offset) for n in NUMBERS]
    found = locator(addresses, [])
    positions = {key(support.C, n): xy(meters, -60) for n, meters in donors.items()}
    return found, LotNeighbours(positions, found.lot_of)


@pytest.mark.parametrize("east", [True, False])
def test_lot_neighbours_decide_the_direction(east: bool) -> None:
    donors = {n: 10.0 * n if east else 400 - 10.0 * n for n in NUMBERS}
    found, lots = lot_world(donors)

    first, later, evidence = ends(found, support.D, lots)

    assert evidence == "lots9"
    assert bool(first[0] < later[0]) is east


def test_too_little_evidence_leaves_the_default_direction() -> None:
    found, lots = lot_world({n: 400 - 10.0 * n for n in NUMBERS}, offset=100)

    first, later, evidence = ends(found, support.D, lots)

    assert evidence == "rule"
    assert first[0] < later[0]  # 서남 → 동북


def test_without_any_building_there_is_no_trial_and_no_estimate() -> None:
    data = LocateInput(
        [address(support.A, 1, 1)], [], support.NAMES, support.LINES, support.city_box()
    )

    result = locate(data)

    assert (result.trials, result.building_xy) == (0, {})
    assert result.estimates[key(support.A, 1)].method == NO_METHOD
    assert [band.size for band in result.bands] == [0, 0, 0]

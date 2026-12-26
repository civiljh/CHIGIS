"""번호와 도로를 따라간 거리. 지어낸 곧은 도로(1km)를 쓴다."""

import numpy as np
import pytest

from chigis.address.numbering import NO_KNOWN, Known, Line, along, between
from chigis.address.roads import Road, join_road


def straight(end: float = 1000.0) -> Road:
    road = join_road([np.array([(0.0, 0.0), (end, 0.0)])])
    assert road is not None
    return road


def known(*items: tuple[int, int, float, float]) -> Known:
    """(본번, 부번, x, y)."""
    main = np.array([i[0] for i in items], float)
    sub = np.array([i[1] for i in items], float)
    xy = np.array([(i[2], i[3]) for i in items], float).reshape(-1, 2)
    return Known(main, sub, xy)


def x_of(line: Line, number: int) -> float:
    point, _, _ = line.at(number)
    return float(point[0])


def test_known_numbers_give_the_direction_and_the_offset() -> None:
    forward = Line(straight(), known((10, 0, 100, 5), (20, 0, 200, 5), (30, 0, 300, 5)))
    backward = Line(straight(), known((10, 0, 900, 5), (20, 0, 800, 5), (30, 0, 700, 5)))

    assert x_of(forward, 25) == pytest.approx(250, abs=3)
    assert x_of(backward, 25) == pytest.approx(750, abs=3)
    assert forward.has_known
    assert forward.spread == pytest.approx(0, abs=3)


def test_numbers_outside_the_known_range_continue_ten_metres_each() -> None:
    line = Line(straight(), known((10, 0, 100, 0), (20, 0, 200, 0)))

    point, reach, over = line.at(30)

    assert point[0] == pytest.approx(300, abs=3)
    assert reach == 100
    assert over == 0


def test_beyond_the_end_of_the_road_is_reported() -> None:
    line = Line(straight(), known((10, 0, 100, 0), (20, 0, 200, 0)))

    point, _, over = line.at(150)

    assert point[0] == pytest.approx(1000, abs=3)
    assert over == pytest.approx(500, abs=5)


def test_two_numbers_close_together_use_the_offset_for_the_direction() -> None:
    line = Line(straight(), known((50, 0, 500, 0), (52, 0, 520, 0)))

    assert x_of(line, 51) == pytest.approx(510, abs=3)
    assert np.isnan(line.spread)


def test_without_known_numbers_the_branch_point_sets_the_start() -> None:
    line = Line(straight(), start=np.array([990.0, 0.0]))

    assert not line.has_known
    assert x_of(line, 1) == pytest.approx(990, abs=3)


def test_without_anything_numbers_go_from_south_west_to_north_east() -> None:
    road = join_road([np.array([(1000.0, 1000.0), (0.0, 0.0)])])
    assert road is not None

    line = Line(road)

    point, reach, _ = line.at(1)
    assert np.hypot(*point) == pytest.approx(10, abs=3)
    assert reach == float("inf")


def test_a_building_far_from_its_number_is_not_used() -> None:
    line = Line(
        straight(),
        known((10, 0, 100, 0), (20, 0, 200, 0), (30, 0, 300, 0), (40, 0, 900, 0)),
    )

    assert list(line.numbers) == [10, 20, 30]


def test_far_from_the_road_and_side_numbers_are_not_used() -> None:
    far = Line(straight(), known((10, 0, 100, 400)))
    sided = Line(straight(), known((10, 0, 100, 0), (15, 7, 800, 0)))

    assert not far.has_known
    assert list(sided.numbers) == [10]


def test_only_side_numbers_are_used_when_nothing_else_is_known() -> None:
    line = Line(straight(), known((10, 7, 100, 0)))

    assert list(line.numbers) == [10]


def test_between_values_interpolate_or_take_the_nearest() -> None:
    xy = np.array([(0.0, 0.0), (100.0, 0.0)])

    point, gap, both = between(np.array([1.0, 3.0]), 2, xy)
    assert (tuple(point), gap, both) == ((50.0, 0.0), 1.0, True)

    point, gap, both = between(np.array([1.0, 3.0]), 5, xy)
    assert (tuple(point), gap, both) == ((100.0, 0.0), 2.0, False)

    point, gap, both = between(np.array([2.0, 2.0]), 2, xy)
    assert (tuple(point), gap, both) == ((0.0, 0.0), 0.0, True)


def test_along_prefers_the_same_number_then_the_road_then_neighbours() -> None:
    road = straight()
    seen = known((10, 0, 100, 0), (20, 0, 200, 0))
    line = Line(road, seen)

    same = along(10, 2, seen, line)
    shape = along(15, 0, seen, line)
    shape0 = along(15, 0, NO_KNOWN, Line(road))
    between_ = along(15, 0, seen, None)
    beyond = along(25, 0, seen, None)

    assert same is not None
    assert (same.how, same.reach, tuple(same.xy)) == ("same", 20.0, (100.0, 0.0))
    assert shape is not None
    assert shape.how == "shape"
    assert shape0 is not None
    assert shape0.how == "shape0"
    assert between_ is not None
    assert (between_.how, tuple(between_.xy)) == ("between", (150.0, 0.0))
    assert beyond is not None
    assert (beyond.how, beyond.reach) == ("beyond", 50.0)
    assert along(15, 0, NO_KNOWN, None) is None

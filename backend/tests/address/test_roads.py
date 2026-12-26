"""도로 조각 잇기. 좌표는 m이며 지어낸 선이다."""

import numpy as np

from chigis.address.roads import Road, join_road


def ways(*lines: list[tuple[float, float]]) -> list[np.ndarray]:
    return [np.array(line, float) for line in lines]


def road_of(*lines: list[tuple[float, float]]) -> Road:
    road = join_road(ways(*lines))
    assert road is not None
    return road


def test_pieces_with_a_small_gap_become_one_line() -> None:
    road = road_of([(0, 0), (100, 0)], [(105, 0), (200, 0)])

    assert road.length == 200
    assert road.gaps == ()
    ends = sorted([tuple(road.at(0.0)), tuple(road.at(road.length))])
    assert ends == [(0, 0), (200, 0)]


def test_a_long_gap_is_remembered_as_unknown_shape() -> None:
    road = road_of([(0, 0), (100, 0)], [(500, 0), (600, 0)])

    assert road.length == 600
    assert len(road.gaps) == 1
    start, end = road.gaps[0]
    assert (end - start) == 400
    middle = (start + end) / 2
    assert road.hole(middle) == 400
    assert road.hole(start - 1) == 0
    assert road.hole(end) == 0


def test_the_longest_path_leaves_out_a_side_branch() -> None:
    road = road_of([(0, 0), (500, 0), (1000, 0)], [(500, 0), (500, 100)])

    assert road.length == 1000
    assert road.line[:, 1].max() == 0


def test_points_closer_than_ten_centimetres_are_the_same_vertex() -> None:
    road = road_of([(0, 0), (100.04, 0)], [(100.0, 0), (200, 0)])

    assert road.length == 200
    assert road.gaps == ()


def test_a_road_without_length_is_left_out() -> None:
    assert join_road([]) is None
    assert join_road(ways([(5, 5), (5, 5)])) is None


def test_where_gives_the_distance_along_and_away_from_the_road() -> None:
    road = road_of([(0, 0), (1000, 0)])

    along, away = road.where(np.array([[250.0, 30.0]]))
    start = tuple(road.at(0.0))

    position = 250 if start == (0, 0) else 750
    assert abs(along[0] - position) <= 2.5
    assert abs(away[0] - 30) < 0.2

"""요청의 경위도 다각형을 EPSG:5179 도형으로 바꾸고 검사하는 일(docs/API.md 6장)을 확인한다."""

import json
import math
from typing import Any

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, Polygon

from chigis.errors import AppError
from chigis.geo.crs import analysis_to_lonlat, lonlat_to_analysis_array
from chigis.zone.geometry import MAX_VERTICES, ZoneShape, build_zone_shape
from chigis.zone.models import PolygonGeometry
from tests.zone.support import (
    BASE_E,
    BASE_N,
    circle,
    polygon_geometry,
    rectangle,
    to_lonlat,
)

# 분석 격자 전체의 경위도 범위(시험용). 경주 주변이며 실제 자료의 값이 아니다.
STUDY = (128.97, 35.633, 129.555, 36.08)

E, N = BASE_E, BASE_N


def build(geometry: PolygonGeometry) -> ZoneShape:
    return build_zone_shape(geometry, STUDY)


def rejected(geometry: PolygonGeometry) -> AppError:
    with pytest.raises(AppError) as caught:
        build(geometry)
    assert caught.value.status_code == 422
    return caught.value


def lonlat_polygon(*rings: list[tuple[float, float]]) -> PolygonGeometry:
    return PolygonGeometry(type="Polygon", coordinates=list(rings))


def reason(error: AppError) -> str:
    assert error.code == "zone_invalid_geometry"
    details = error.details
    assert isinstance(details, dict)
    text = details["reason"]
    assert isinstance(text, str)
    return text


# --- 바른 도형 --------------------------------------------------------------------------------


def test_a_rectangle_keeps_its_area_perimeter_and_centre() -> None:
    shape = build(polygon_geometry(rectangle(E + 50, N + 50, E + 250, N + 150)))

    assert shape.area_m2 == pytest.approx(20_000, abs=0.1)
    assert shape.perimeter_m == pytest.approx(600, abs=0.01)
    lon, lat = analysis_to_lonlat(E + 150, N + 100)
    assert shape.center == (round(lon, 6), round(lat, 6))


def test_bounds_are_the_extremes_of_the_input_vertices_with_six_decimals() -> None:
    ring = [(129.2100001, 35.83), (129.22, 35.8300004), (129.22, 35.8399999), (129.2100001, 35.83)]

    shape = build(lonlat_polygon(ring))

    assert shape.bounds == (129.21, 35.83, 129.22, 35.84)


def test_the_centre_of_a_triangle_is_the_centroid() -> None:
    triangle = [(E, N), (E + 300, N), (E, N + 300), (E, N)]

    shape = build(polygon_geometry(triangle))

    lon, lat = analysis_to_lonlat(E + 100, N + 100)
    assert shape.center == pytest.approx((lon, lat), abs=2e-6)


def test_a_hole_is_subtracted_from_the_area_and_counted_in_the_perimeter() -> None:
    outer = rectangle(E + 50, N + 50, E + 350, N + 350)
    hole = rectangle(E + 150, N + 150, E + 250, N + 250)

    shape = build(polygon_geometry(outer, hole))

    assert shape.area_m2 == pytest.approx(90_000 - 10_000, abs=0.1)
    assert shape.perimeter_m == pytest.approx(4 * 300 + 4 * 100, abs=0.01)


def test_long_edges_are_split_so_that_no_segment_is_longer_than_100_metres() -> None:
    shape = build(polygon_geometry(rectangle(E - 3000, N - 3000, E + 3000, N + 3000)))

    lengths = np.hypot(*np.diff(shapely.get_coordinates(shape.polygon.exterior), axis=0).T)

    assert lengths.max() <= 100.0
    assert lengths.size >= 4 * 60


def test_splitting_the_edges_follows_the_straight_lines_in_lonlat() -> None:
    # 경위도에서 곧은 변은 EPSG:5179에서 휘어진다. 나눈 점들이 그 곡선 위에 있어야 한다.
    ring = [(129.19, 35.80), (129.29, 35.80), (129.29, 35.88), (129.19, 35.88), (129.19, 35.80)]

    shape = build(lonlat_polygon(ring))

    lon = np.linspace(129.19, 129.29, 2001)
    east, north = lonlat_to_analysis_array(lon, np.full_like(lon, 35.80))
    truth = shapely.points(east, north)
    assert shapely.distance(truth, shape.polygon.exterior).max() < 0.05


def test_the_vertex_count_is_the_number_of_points_without_the_closing_ones() -> None:
    at_limit = circle(E, N, 2000, MAX_VERTICES)
    assert len(at_limit) == MAX_VERTICES + 1

    build(polygon_geometry(at_limit))

    error = rejected(polygon_geometry(circle(E, N, 2000, MAX_VERTICES + 1)))
    assert "꼭짓점" in reason(error)
    assert "2,000" in reason(error)


def test_the_vertex_count_adds_up_over_all_rings() -> None:
    outer = circle(E, N, 2000, 1500)
    hole = circle(E, N, 500, 500)
    build(polygon_geometry(outer, hole))  # 1,500 + 500 = 2,000

    error = rejected(polygon_geometry(outer, circle(E, N, 500, 501)))

    assert "꼭짓점" in reason(error)


def test_a_repeated_point_is_not_a_defect() -> None:
    ring = to_lonlat(rectangle(E + 50, N + 50, E + 250, N + 250))
    ring = [ring[0], ring[1], ring[1], *ring[2:]]

    shape = build(lonlat_polygon(ring))

    assert shape.area_m2 == pytest.approx(40_000, abs=0.1)


# --- 잘못된 고리 ------------------------------------------------------------------------------


def test_an_unclosed_ring_is_rejected_instead_of_being_closed_for_the_user() -> None:
    ring = to_lonlat(rectangle(E + 50, N + 50, E + 250, N + 250))[:-1]

    error = rejected(lonlat_polygon(ring))

    assert "닫혀" in reason(error)


def test_an_unclosed_hole_is_rejected_too() -> None:
    outer = to_lonlat(rectangle(E + 50, N + 50, E + 350, N + 350))
    hole = to_lonlat(rectangle(E + 150, N + 150, E + 250, N + 250))[:-1]

    error = rejected(lonlat_polygon(outer, hole))

    assert "닫혀" in reason(error)


@pytest.mark.parametrize(
    "ring",
    [
        [],
        [(129.21, 35.83)],
        [(129.21, 35.83), (129.21, 35.83)],
        [(129.21, 35.83), (129.22, 35.83), (129.21, 35.83)],
    ],
)
def test_a_ring_with_fewer_than_four_points_is_rejected(
    ring: list[tuple[float, float]],
) -> None:
    error = rejected(lonlat_polygon(ring))

    assert "4개" in reason(error)


def test_a_bowtie_is_reported_as_crossing_lines_not_as_too_small() -> None:
    bowtie = [(E, N), (E + 300, N + 300), (E + 300, N), (E, N + 300), (E, N)]

    error = rejected(polygon_geometry(bowtie))

    assert reason(error) == "선이 서로 교차합니다."


def test_a_ring_that_touches_itself_is_reported_as_crossing() -> None:
    ring = [(0, 0), (200, 0), (100, 100), (200, 200), (0, 200), (100, 100), (0, 0)]
    shifted = [(E + x, N + y) for x, y in ring]

    assert reason(rejected(polygon_geometry(shifted))) == "선이 서로 교차합니다."


@pytest.mark.parametrize(
    ("holes", "words"),
    [
        ([rectangle(E + 1000, N + 1000, E + 1100, N + 1100)], "바깥"),
        (
            [
                rectangle(E + 20, N + 20, E + 280, N + 280),
                rectangle(E + 100, N + 100, E + 150, N + 150),
            ],
            "구멍 안에",
        ),
    ],
)
def test_holes_that_do_not_fit_are_rejected(holes: list[Any], words: str) -> None:
    outer = rectangle(E, N, E + 300, N + 300)

    error = rejected(polygon_geometry(outer, *holes))

    assert words in reason(error)


# 점이 변 위에 정확히 놓여야 하는 시험은 경위도로 직접 만든다(EPSG:5179 점을 바꾸면 어긋난다).
SHELL = [(129.20, 35.80), (129.22, 35.80), (129.22, 35.82), (129.20, 35.82), (129.20, 35.80)]


def test_a_hole_that_cuts_the_zone_in_two_is_rejected() -> None:
    diamond = [
        (129.21, 35.80),
        (129.215, 35.81),
        (129.21, 35.82),
        (129.205, 35.81),
        (129.21, 35.80),
    ]

    error = rejected(lonlat_polygon(SHELL, diamond))

    assert "나뉩니다" in reason(error)


def test_two_identical_holes_are_rejected() -> None:
    hole = [(129.205, 35.805), (129.215, 35.805), (129.215, 35.815), (129.205, 35.805)]

    error = rejected(lonlat_polygon(SHELL, hole, hole))

    assert error.code == "zone_invalid_geometry"


def test_a_ring_of_points_on_one_line_is_not_an_area() -> None:
    flat = [(129.20, 35.80), (129.21, 35.80), (129.22, 35.80), (129.20, 35.80)]

    error = rejected(lonlat_polygon(flat))

    assert error.code == "zone_invalid_geometry"


def test_the_reason_never_repeats_the_coordinates_that_were_sent() -> None:
    bowtie = [(E, N), (E + 300, N + 300), (E + 300, N), (E, N + 300), (E, N)]
    geometry = polygon_geometry(bowtie)

    error = rejected(geometry)

    sent = json.dumps(geometry.model_dump()["coordinates"])
    for number in ("129.", "35.8", str(E), str(N)):
        assert number not in json.dumps(error.details, ensure_ascii=False)
        assert number not in error.message
    assert "129." in sent


def test_a_boundary_that_is_absurdly_long_is_rejected_before_it_is_split() -> None:
    zigzag = []
    for index in range(998):
        zigzag.append((128.2 + index * 0.0025, 34.2 if index % 2 == 0 else 36.8))
    # 100㎢를 넘으면 "너무 넓음"이 되므로, 지그재그를 0.0001도 위로 옮긴 선과 이어 띠로 만든다
    back = [(lon, lat + 0.0001) for lon, lat in reversed(zigzag)]
    ring = [*zigzag, *back, zigzag[0]]

    error = rejected(lonlat_polygon(ring))

    assert "길이" in reason(error)


def serpentine_road(legs: int, direction: str) -> PolygonGeometry:
    """길이 25km, 폭 20m인 띠를 500m 간격으로 이어 붙인 지그재그 도로. 둘레는 띠마다 약 50km다."""
    path = []
    for leg in range(legs):
        ends = (-12_500, 12_500) if leg % 2 == 0 else (12_500, -12_500)
        for along in ends:
            east, north = (along, 500 * leg) if direction == "동서" else (500 * leg, along)
            path.append((E + east, N + north))
    road = LineString(path).buffer(10, cap_style="flat", join_style="mitre")
    return polygon_geometry([(x, y) for x, y in road.exterior.coords])


@pytest.mark.parametrize("direction", ["동서", "남북"])
def test_a_long_road_with_about_200_km_of_boundary_is_accepted(direction: str) -> None:
    shape = build(serpentine_road(4, direction))

    assert shape.perimeter_m == pytest.approx(203_000, rel=0.01)
    assert shape.area_m2 <= 100_000_000


@pytest.mark.parametrize("direction", ["동서", "남북"])
def test_about_350_km_of_boundary_is_rejected_as_too_long(direction: str) -> None:
    error = rejected(serpentine_road(7, direction))

    assert error.code == "zone_invalid_geometry"
    assert reason(error) == (
        "선의 전체 길이가 너무 깁니다(약 300km까지). 모양을 단순하게 그려 주세요."
    )


# --- 면적 한계 ------------------------------------------------------------------------------


@pytest.mark.parametrize(("width", "height"), [(9, 11), (5, 5), (1, 99.9)])
def test_zones_below_100_square_metres_are_too_small(width: float, height: float) -> None:
    geometry = polygon_geometry(rectangle(E + 50, N + 50, E + 50 + width, N + 50 + height))

    assert rejected(geometry).code == "zone_too_small"


@pytest.mark.parametrize(("width", "height"), [(10, 10), (10.1, 10)])
def test_a_zone_of_100_square_metres_is_accepted(width: float, height: float) -> None:
    # 경위도를 왕복하면 100㎡가 99.99999㎡가 될 수 있다. 표시값이 100.0이면 받는다.
    shape = build(polygon_geometry(rectangle(E + 50, N + 50, E + 50 + width, N + 50 + height)))

    assert shape.area_m2 == pytest.approx(width * height, abs=0.01)


def test_zones_up_to_100_square_kilometres_are_accepted_and_larger_ones_are_not() -> None:
    build(polygon_geometry(rectangle(E - 4995, N - 4995, E + 4995, N + 4995)))

    error = rejected(polygon_geometry(rectangle(E - 5005, N - 5005, E + 5005, N + 5005)))

    assert error.code == "zone_too_large"


# --- 좌표 범위 --------------------------------------------------------------------------------


def test_a_zone_drawn_in_seoul_is_outside_the_study_area() -> None:
    ring = [(126.97, 37.55), (126.98, 37.55), (126.98, 37.57), (126.97, 37.55)]

    assert rejected(lonlat_polygon(ring)).code == "zone_outside_study_area"


def test_a_zone_that_covers_half_the_country_is_too_large() -> None:
    ring = [(126.0, 34.0), (130.5, 34.0), (130.5, 38.0), (126.0, 38.0), (126.0, 34.0)]

    assert rejected(lonlat_polygon(ring)).code == "zone_too_large"


def test_a_wide_rectangle_with_a_long_boundary_is_too_large_rather_than_too_long() -> None:
    # 약 117×144km. 둘레 제한도 넘지만 "모양을 단순하게"가 아니라 "너무 넓다"고 알린다
    ring = [(128.5, 35.2), (129.8, 35.2), (129.8, 36.5), (128.5, 36.5), (128.5, 35.2)]

    assert rejected(lonlat_polygon(ring)).code == "zone_too_large"


def test_a_range_violation_that_still_touches_the_study_area_is_too_large() -> None:
    # 좌표 하나만 범위(위도 37) 밖이어도 분석 격자와 겹치면 너무 넓다고 알린다
    ring = [(129.2, 35.8), (129.3, 35.8), (129.3, 37.2), (129.2, 35.8)]

    assert rejected(lonlat_polygon(ring)).code == "zone_too_large"


def test_a_range_violation_far_from_the_study_area_is_outside() -> None:
    ring = [(132.0, 33.0), (132.1, 33.0), (132.1, 33.1), (132.0, 33.0)]

    assert rejected(lonlat_polygon(ring)).code == "zone_outside_study_area"


def test_a_self_crossing_shape_is_reported_even_when_it_is_far_away() -> None:
    ring = [(126.0, 37.0), (126.1, 37.1), (126.1, 37.0), (126.0, 37.1), (126.0, 37.0)]

    assert rejected(lonlat_polygon(ring)).code == "zone_invalid_geometry"


def test_the_shape_is_a_polygon_in_the_analysis_coordinate_system() -> None:
    shape = build(polygon_geometry(rectangle(E + 50, N + 50, E + 250, N + 150)))

    assert isinstance(shape.polygon, Polygon)
    minx, miny, maxx, maxy = shape.polygon.bounds
    assert math.isclose(minx, E + 50, abs_tol=0.01)
    assert math.isclose(miny, N + 50, abs_tol=0.01)
    assert math.isclose(maxx, E + 250, abs_tol=0.01)
    assert math.isclose(maxy, N + 150, abs_tol=0.01)

"""화면용 좌표: 단순화, 경도·위도 6자리, 잘못된 도형 복구.

좌표는 모두 시험용으로 지어낸 것이다(위치만 경주 시내 부근).
"""

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import analysis_to_lonlat_array, lonlat_to_analysis_array
from chigis.mapdata import screen
from chigis.risk.errors import OutputCheckError

E0 = 1_155_000
N0 = 1_760_000


def to_analysis(geometry: BaseGeometry) -> BaseGeometry:
    """경도·위도 도형을 EPSG:5179로 되돌려 면적과 길이를 잰다."""

    def convert(coords: np.ndarray) -> np.ndarray:
        easting, northing = lonlat_to_analysis_array(coords[:, 0], coords[:, 1])
        return np.column_stack([easting, northing])

    return shapely.transform(geometry, convert)


def rounded_only(geometry: BaseGeometry) -> BaseGeometry:
    """복구 없이 변환·반올림만 한 결과(시험의 전제를 확인하는 데 쓴다)."""

    def convert(coords: np.ndarray) -> np.ndarray:
        lon, lat = analysis_to_lonlat_array(coords[:, 0], coords[:, 1])
        return np.round(np.column_stack([lon, lat]), 6)

    return shapely.transform(geometry, convert)


def jittered_square(west: float, south: float, size: float, step: float = 5.0) -> Polygon:
    """변마다 0.3m씩 톱니가 있는 정사각형. 1m 단순화로 톱니가 사라진다."""
    offsets = np.arange(0.0, size, step)
    wiggle = np.where(np.arange(offsets.size) % 2 == 1, 0.3, 0.0)
    bottom = [(west + d, south - w) for d, w in zip(offsets, wiggle, strict=True)]
    right = [(west + size + w, south + d) for d, w in zip(offsets, wiggle, strict=True)]
    top = [(west + size - d, south + size + w) for d, w in zip(offsets, wiggle, strict=True)]
    left = [(west - w, south + size - d) for d, w in zip(offsets, wiggle, strict=True)]
    return Polygon(bottom + right + top + left)


# --- 좌표 ----------------------------------------------------------------------------------------


def test_coordinates_are_longitude_then_latitude_with_at_most_six_decimals() -> None:
    result = screen.screen_polygon(box(E0, N0, E0 + 100, N0 + 100), 1.0)

    coordinates = shapely.get_coordinates(result)
    assert coordinates.shape[1] == 2
    assert ((coordinates[:, 0] > 128) & (coordinates[:, 0] < 131)).all()
    assert ((coordinates[:, 1] > 34) & (coordinates[:, 1] < 37)).all()
    for value in coordinates.ravel().tolist():
        assert value == round(value, 6)
    assert to_analysis(result).hausdorff_distance(box(E0, N0, E0 + 100, N0 + 100)) < 0.2


def test_polygon_exterior_rings_are_counter_clockwise() -> None:
    clockwise = Polygon([(E0, N0), (E0, N0 + 50), (E0 + 50, N0 + 50), (E0 + 50, N0)])

    result = screen.screen_polygon(clockwise, 1.0)

    assert isinstance(result, Polygon)
    assert shapely.is_ccw(result.exterior)


# --- 면 단순화 ------------------------------------------------------------------------------------


def test_a_large_polygon_is_simplified() -> None:
    original = jittered_square(E0, N0, 500)

    result = screen.screen_polygon(original, 1.0)

    assert shapely.get_num_coordinates(result) < shapely.get_num_coordinates(original) / 3
    assert to_analysis(result).area == pytest.approx(original.area, rel=0.005)


@pytest.mark.parametrize("size", [0.5, 0.8])
def test_a_polygon_that_simplification_would_flatten_keeps_the_original(size: float) -> None:
    tiny = box(E0, N0, E0 + size, N0 + size)
    # 전제: 단순화하면 면적이 절반이 되거나(위상 보존) 아예 사라진다.
    assert shapely.simplify(tiny, 1.0, preserve_topology=True).area < 0.6 * tiny.area
    assert shapely.simplify(tiny, 1.0, preserve_topology=False).is_empty

    result = screen.screen_polygon(tiny, 1.0)

    assert shapely.get_num_coordinates(result) == 5
    assert to_analysis(result).area == pytest.approx(tiny.area, rel=0.25)  # 6자리 반올림 오차


def test_one_collapsing_part_keeps_the_whole_original() -> None:
    big = jittered_square(E0, N0, 200)
    tiny = box(E0 + 300, N0, E0 + 300.8, N0 + 0.8)
    original = MultiPolygon([big, tiny])

    result = screen.screen_polygon(original, 1.0)

    assert shapely.get_num_geometries(result) == 2
    assert shapely.get_num_coordinates(result) == shapely.get_num_coordinates(original)


def test_a_thin_ring_keeps_its_hole_and_area() -> None:
    # 지정구역을 둘러싼 폭 1.5m의 보호구역: 1m 단순화로 고리 면적이 크게 달라질 수 있다.
    outer = jittered_square(E0, N0, 100, step=4.0)
    ring = outer.difference(outer.buffer(-1.5))

    result = screen.screen_polygon(ring, 1.0)

    assert shapely.get_num_interior_rings(shapely.get_parts(result)[0]) == 1
    assert to_analysis(result).area == pytest.approx(ring.area, rel=0.12)


# --- 잘못된 도형 --------------------------------------------------------------------------------


def test_a_polygon_that_rounding_breaks_is_repaired() -> None:
    # 폭 2cm의 좁은 홈: 소수 6자리(약 10cm)로 반올림하면 두 변이 엇갈린다.
    slit = Polygon(
        [
            (E0, N0),
            (E0 + 10, N0),
            (E0 + 10, N0 + 10),
            (E0, N0 + 10),
            (E0, N0 + 5.033),
            (E0 + 9, N0 + 5.033),
            (E0 + 9, N0 + 5.013),
            (E0, N0 + 5.013),
        ]
    )
    assert slit.is_valid
    assert not rounded_only(slit).is_valid  # 전제

    result = screen.screen_polygon(slit, 1.0)

    assert result.is_valid
    assert result.geom_type in ("Polygon", "MultiPolygon")
    assert to_analysis(result).area == pytest.approx(slit.area, rel=0.02)


def test_a_polygon_that_cannot_be_shown_at_six_decimals_is_an_error() -> None:
    with pytest.raises(OutputCheckError, match="6자리"):
        screen.screen_polygon(box(E0, N0, E0 + 0.001, N0 + 0.001), 1.0)


# --- 선 -------------------------------------------------------------------------------------------


def test_lines_are_simplified_with_the_given_tolerance() -> None:
    x = np.arange(0.0, 1000.0, 20.0)
    jitter = np.where(np.arange(x.size) % 2 == 1, 2.0, 0.0)
    bend = np.where(x == 500.0, 40.0, 0.0)
    original = LineString(np.column_stack([E0 + x, N0 + jitter + bend]))

    result = screen.screen_line(original, 3.0)

    assert result.geom_type == "LineString"
    assert shapely.get_num_coordinates(result) < 8  # 2m 흔들림은 사라진다
    apex = shapely.Point(original.coords[25])  # x=500m의 꼭대기(40m 굽이)
    assert to_analysis(result).distance(apex) < 0.2


def test_a_line_that_simplification_would_collapse_keeps_the_original() -> None:
    loop = LineString([(E0, N0), (E0 + 1, N0), (E0 + 1, N0 + 1), (E0, N0 + 1), (E0, N0)])

    result = screen.screen_line(loop, 3.0)

    assert to_analysis(result).length == pytest.approx(4.0, rel=0.1)


# --- 단순화 없이 --------------------------------------------------------------------------------


def test_to_screen_keeps_every_vertex() -> None:
    line = LineString([(E0, N0), (E0 + 0.5, N0 + 0.2), (E0 + 100, N0)])

    result = screen.to_screen(line)

    assert shapely.get_num_coordinates(result) == 3
    lon, lat = shapely.get_coordinates(result)[0]
    assert (lon, lat) == pytest.approx((129.2158, 35.8240), abs=0.01)

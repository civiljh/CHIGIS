from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.geometry.base import BaseGeometry

from chigis.geo.errors import InputDataError
from chigis.geo.vectors import nearest_distances, read_boundary, read_waterways
from tests.geo import synthetic as syn

LINE = LineString([(0, 0), (1000, 0)])


def distances(lines: tuple[BaseGeometry, ...], points: list[tuple[float, float]]) -> list[float]:
    xs = np.array([x for x, _ in points], dtype=np.float64)
    ys = np.array([y for _, y in points], dtype=np.float64)
    return [float(value) for value in nearest_distances(lines, xs, ys)]


# --- 하천까지의 거리 ---


def test_distance_to_a_straight_line_is_the_perpendicular_distance() -> None:
    result = distances((LINE,), [(500, 30), (500, -70), (0, 5), (1000, 0), (250, 0)])

    assert result == pytest.approx([30.0, 70.0, 5.0, 0.0, 0.0])


def test_distance_beyond_the_end_of_a_line_is_measured_to_the_endpoint() -> None:
    result = distances((LINE,), [(-40, 30), (1030, -40)])

    assert result == pytest.approx([50.0, 50.0])


def test_distance_uses_the_nearest_of_several_lines() -> None:
    far = LineString([(0, 500), (1000, 500)])

    result = distances((LINE, far), [(500, 100), (500, 400), (500, 250)])

    assert result == pytest.approx([100.0, 100.0, 250.0])


def test_distance_to_a_multi_part_line() -> None:
    parts = MultiLineString([[(0, 0), (10, 0)], [(0, 100), (10, 100)]])

    assert nearest_distances((parts,), np.array([5.0]), np.array([90.0]))[0] == pytest.approx(10.0)


def test_distance_without_lines_is_an_error() -> None:
    with pytest.raises(InputDataError, match="하천이 없습니다"):
        nearest_distances((), np.array([0.0]), np.array([0.0]))


def test_every_point_gets_a_distance() -> None:
    xs = np.linspace(0, 1000, 5000)
    ys = np.linspace(-300, 300, 5000)

    result = nearest_distances((LINE,), xs, ys)

    assert np.isfinite(result).all()
    assert np.allclose(result, np.abs(ys), atol=1e-9)


# --- 수계 파일 읽기 ---


def test_canal_is_left_out_of_both_distance_lists(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    syn.write_waterways(path)

    waterways = read_waterways(path)

    assert len(waterways.river) == 1
    assert len(waterways.river_or_stream) == 2


def test_lines_outside_the_boundary_are_kept(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    syn.write_waterways(path)

    waterways = read_waterways(path)

    boundary = syn.boundary_polygon()
    assert all(not line.intersects(boundary) for line in waterways.river_or_stream)


def test_unknown_kind_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    syn.write_waterways(path, [("river", LINE), ("ditch", LINE)])

    with pytest.raises(InputDataError, match="ditch"):
        read_waterways(path)


def test_missing_river_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    syn.write_waterways(path, [("stream", LINE), ("canal", LINE)])

    with pytest.raises(InputDataError, match="river가 없어"):
        read_waterways(path)


def test_waterways_without_a_kind_column_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    gpd.GeoDataFrame({"osm_id": [1]}, geometry=[LINE], crs="EPSG:5179").to_file(
        path, layer="waterways", driver="GPKG"
    )

    with pytest.raises(InputDataError, match="kind 열이 없습니다"):
        read_waterways(path)


def test_waterways_with_an_empty_kind_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    gpd.GeoDataFrame(
        {"osm_id": [1, 2], "kind": ["river", None]}, geometry=[LINE, LINE], crs="EPSG:5179"
    ).to_file(path, layer="waterways", driver="GPKG")

    with pytest.raises(InputDataError, match="빈 값"):
        read_waterways(path)


def test_waterways_that_are_not_lines_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    gpd.GeoDataFrame(
        {"osm_id": [1, 2], "kind": ["river", "stream"]},
        geometry=[LINE, Point(1, 1)],
        crs="EPSG:5179",
    ).to_file(path, layer="waterways", driver="GPKG")

    with pytest.raises(InputDataError, match="선이 아닌 도형"):
        read_waterways(path)


def test_waterways_in_another_crs_are_rejected_not_converted(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    syn.write_waterways(path, crs="EPSG:4326")

    with pytest.raises(InputDataError, match="기대와 다릅니다"):
        read_waterways(path)


def test_waterways_without_a_crs_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    syn.write_waterways(path, crs=None)

    with pytest.raises(InputDataError, match="좌표계 정보가 없습니다"):
        read_waterways(path)


def test_wrong_layer_name_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "waterways.gpkg"
    gpd.GeoDataFrame({"osm_id": [1], "kind": ["river"]}, geometry=[LINE], crs="EPSG:5179").to_file(
        path, layer="rivers", driver="GPKG"
    )

    with pytest.raises(InputDataError, match="'waterways' 레이어"):
        read_waterways(path)


# --- 경계 파일 읽기 ---


def test_boundary_is_read_as_one_polygon(tmp_path: Path) -> None:
    path = tmp_path / "boundary.gpkg"
    syn.write_boundary(path)

    boundary = read_boundary(path)

    assert boundary.geom_type == "MultiPolygon"
    assert boundary.area == pytest.approx(syn.boundary_polygon().area)


def test_boundary_in_another_crs_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "boundary.gpkg"
    syn.write_boundary(path, crs="EPSG:4326")

    with pytest.raises(InputDataError, match="기대와 다릅니다"):
        read_boundary(path)


def test_boundary_without_a_crs_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "boundary.gpkg"
    syn.write_boundary(path, crs=None)

    with pytest.raises(InputDataError, match="좌표계 정보가 없습니다"):
        read_boundary(path)


def test_boundary_must_be_a_single_feature(tmp_path: Path) -> None:
    path = tmp_path / "boundary.gpkg"
    polygon = syn.boundary_polygon()
    gpd.GeoDataFrame({"name": ["a", "b"]}, geometry=[polygon, polygon], crs="EPSG:5179").to_file(
        path, layer="boundary", driver="GPKG"
    )

    with pytest.raises(InputDataError, match="1건이어야"):
        read_boundary(path)


def test_invalid_boundary_is_not_silently_repaired(tmp_path: Path) -> None:
    path = tmp_path / "boundary.gpkg"
    bow_tie = Polygon([(0, 0), (10, 10), (10, 0), (0, 10)])
    gpd.GeoDataFrame({"name": ["x"]}, geometry=[bow_tie], crs="EPSG:5179").to_file(
        path, layer="boundary", driver="GPKG"
    )

    with pytest.raises(InputDataError, match="유효하지 않습니다"):
        read_boundary(path)


def test_boundary_must_be_an_area(tmp_path: Path) -> None:
    path = tmp_path / "boundary.gpkg"
    gpd.GeoDataFrame({"name": ["x"]}, geometry=[LINE], crs="EPSG:5179").to_file(
        path, layer="boundary", driver="GPKG"
    )

    with pytest.raises(InputDataError, match="면\\(Polygon\\)"):
        read_boundary(path)

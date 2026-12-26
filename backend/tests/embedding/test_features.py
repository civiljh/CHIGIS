"""둘레 값·자기 값을 화소를 하나씩 더한 값과 견준다. 래스터와 구역은 인공 자료다."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pytest
import rasterio
import shapely
from numpy.typing import NDArray
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.geometry.base import BaseGeometry

from chigis.embedding import features
from chigis.embedding.errors import EmbeddingError
from chigis.embedding.features import compute_features
from chigis.ingest import aef
from tests.embedding.support import random_bands, write_raster

WEST, NORTH = 499_000.0, 3_961_200.0
SIZE = 240  # 화소. 2.4km
NODATA = aef.NODATA


def cells(count: int = 3) -> tuple[list[str], NDArray[np.int64], NDArray[np.int64]]:
    """래스터 가운데의 count×count 100m 격자(EPSG:5179 왼쪽 아래 모서리)."""
    x, y = aef.embedding_to_analysis(np.array([WEST + SIZE * 5.0]), np.array([NORTH - SIZE * 5.0]))
    east0 = int(x[0] // 100) * 100 - 100
    north0 = int(y[0] // 100) * 100 - 100
    easting = np.array([east0 + 100 * i for _ in range(count) for i in range(count)])
    northing = np.array([north0 + 100 * j for j in range(count) for _ in range(count)])
    ids = [f"100m_E{e}_N{n}" for e, n in zip(easting, northing, strict=True)]
    return ids, easting, northing


def center_pixel(easting: int, northing: int) -> tuple[int, int]:
    x, y = aef.analysis_to_embedding(np.array([easting + 50.0]), np.array([northing + 50.0]))
    return int((NORTH - y[0]) // 10), int((x[0] - WEST) // 10)


def pixel_boxes() -> NDArray[np.object_]:
    rows, cols = np.mgrid[0:SIZE, 0:SIZE]
    boxes = shapely.box(
        WEST + cols * 10, NORTH - (rows + 1) * 10, WEST + (cols + 1) * 10, NORTH - rows * 10
    )
    return np.asarray(boxes, dtype=np.object_)


def touched(zones: Sequence[BaseGeometry]) -> NDArray[np.bool_]:
    boxes = pixel_boxes()
    mask = np.zeros((SIZE, SIZE), dtype=np.bool_)
    for zone in zones:
        mask |= shapely.intersects(boxes, zone)
    return mask


def ring_of(row: int, col: int) -> NDArray[np.bool_]:
    rows, cols = np.mgrid[0:SIZE, 0:SIZE]
    squared = ((rows - row) ** 2 + (cols - col) ** 2) * 100  # m²
    return np.asarray((squared > 150**2) & (squared <= 500**2))


def unit(data: NDArray[np.int8], chosen: NDArray[np.bool_]) -> NDArray[np.float64]:
    values = data[:, chosen].astype(np.float64)
    mean = (np.sign(values) * (values / 127.5) ** 2).mean(axis=1)
    return np.asarray(mean / np.linalg.norm(mean))


def by_pixel(
    data: NDArray[np.int8],
    zones: Sequence[BaseGeometry],
    easting: NDArray[np.int64],
    northing: NDArray[np.int64],
) -> tuple[NDArray[np.float64], NDArray[np.float64], list[int], list[int]]:
    """화소를 하나씩 골라 구한 둘레 값, 자기 값, 유효 둘레 화소 수, 구역 화소 수."""
    valid = data[0] != NODATA
    zone = touched(zones)
    rows, cols = np.mgrid[0:SIZE, 0:SIZE]
    x, y = aef.embedding_to_analysis(
        WEST + cols.ravel() * 10 + 5.0, NORTH - rows.ravel() * 10 - 5.0
    )
    x, y = x.reshape(SIZE, SIZE), y.reshape(SIZE, SIZE)
    ring, own, counts, zones_in = [], [], [], []
    for east, north in zip(easting, northing, strict=True):
        around = ring_of(*center_pixel(int(east), int(north))) & valid
        in_zone = int((around & zone).sum())
        used = around if in_zone * 10 > int(around.sum()) * 9 else around & ~zone
        ring.append(unit(data, used))
        inside = valid & (x >= east) & (x < east + 100) & (y >= north) & (y < north + 100)
        own.append(unit(data, inside))
        counts.append(int(around.sum()))
        zones_in.append(in_zone)
    return np.stack(ring), np.stack(own), counts, zones_in


def raster(tmp_path: Path, data: NDArray[np.int8]) -> Path:
    return write_raster(tmp_path / "embeddings.tif", data, west=WEST, north=NORTH)


def zones_near(easting: NDArray[np.int64], northing: NDArray[np.int64]) -> list[BaseGeometry]:
    row, col = center_pixel(int(easting[0]), int(northing[0]))
    cx, cy = WEST + col * 10 + 5.0, NORTH - row * 10 - 5.0
    return [
        box(cx + 100, cy - 400, cx + 420, cy + 260),  # 둘레의 한쪽을 크게 덮는다
        Polygon([(cx - 340, cy - 20), (cx - 205, cy + 3), (cx - 260, cy + 155)]),
    ]


def test_ring_and_own_values_match_pixel_by_pixel_sums(tmp_path: Path) -> None:
    data = random_bands(SIZE, SIZE)
    data[:, 40:75, 90:130] = NODATA  # 둘레 일부의 자료 없음
    ids, easting, northing = cells()
    zones = zones_near(easting, northing)

    result = compute_features(raster(tmp_path, data), zones, ids, easting, northing)

    ring, own, counts, in_zone = by_pixel(data, zones, easting, northing)
    np.testing.assert_allclose(result.ring, ring, rtol=0, atol=1e-12)
    np.testing.assert_allclose(result.own, own, rtol=0, atol=1e-12)
    np.testing.assert_allclose(np.linalg.norm(result.ring, axis=1), 1.0, atol=1e-12)
    stats = result.stats
    assert (stats.cells, stats.zone_not_excluded_cells) == (9, 0)
    assert stats.ring_valid_min == min(counts)
    assert stats.ring_valid_median == float(np.median(counts))
    assert stats.zone_pixel_share == pytest.approx(sum(in_zone) / sum(counts), abs=1e-15)
    assert sum(in_zone) > 0


def test_window_sums_are_exact_integer_sums() -> None:
    generator = np.random.default_rng(3)
    values = generator.integers(-16129, 16130, size=(130, 120)).astype(np.int32)
    rows = generator.integers(50, 80, size=25)
    cols = generator.integers(50, 70, size=25)

    sums = features.window_sums(values, rows, cols, features.ring_runs())

    grid_rows, grid_cols = np.mgrid[0:130, 0:120]
    for row, col, got in zip(rows, cols, sums, strict=True):
        squared = ((grid_rows - row) ** 2 + (grid_cols - col) ** 2) * 100
        ring = (squared > 150**2) & (squared <= 500**2)
        assert got == int(values[ring].astype(np.int64).sum())


def test_the_ring_holds_the_pixels_between_150_and_500_metres() -> None:
    rows, cols = np.mgrid[-60:61, -60:61]
    squared = rows**2 + cols**2
    expected = set(zip(*np.nonzero((squared > 15**2) & (squared <= 50**2)), strict=True))

    pixels = {
        (row + 60, col + 60)
        for row, first, last in features.ring_runs()
        for col in range(first, last + 1)
    }

    assert pixels == expected
    assert sum(last - first + 1 for _, first, last in features.ring_runs()) == len(expected)


@pytest.mark.parametrize("boxes_at_once", [3, 50_000], ids=["in-pieces", "at-once"])
def test_zone_pixels_are_those_that_touch_a_zone(
    boxes_at_once: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(features, "_BOXES_AT_ONCE", boxes_at_once)
    grid = features.PixelGrid(WEST, NORTH, SIZE, SIZE)
    inside_one = box(WEST + 23, NORTH - 57, WEST + 27, NORTH - 53)  # 5행 2열 안
    on_a_line = box(WEST + 100, NORTH - 207, WEST + 107, NORTH - 203)  # 왼쪽 변이 화소 경계
    at_a_corner = box(WEST + 300, NORTH - 300, WEST + 304, NORTH - 296)  # 모서리에서 시작
    slanted = Polygon(
        [(WEST + 512, NORTH - 401), (WEST + 731, NORTH - 455), (WEST + 600, NORTH - 690)]
    )

    for zone in (inside_one, on_a_line, at_a_corner, slanted):
        np.testing.assert_array_equal(features.zone_mask([zone], grid), touched([zone]))

    assert np.argwhere(features.zone_mask([inside_one], grid)).tolist() == [[5, 2]]
    assert np.argwhere(features.zone_mask([on_a_line], grid)).tolist() == [[20, 9], [20, 10]]
    assert features.zone_mask([at_a_corner], grid).sum() == 4


@pytest.mark.parametrize(("extra", "unexcluded"), [(0, 0), (1, 1)])
def test_a_ring_of_which_more_than_90_percent_is_zone_keeps_it(
    tmp_path: Path, extra: int, unexcluded: int
) -> None:
    data = random_bands(SIZE, SIZE, seed=11)
    ids, easting, northing = cells(1)
    row, col = center_pixel(int(easting[0]), int(northing[0]))
    ring = np.argwhere(ring_of(row, col))
    # 유효 둘레 화소 수를 10의 배수로 맞춘 뒤, 정확히 90%(+extra개)를 구역으로 한다.
    for spot_row, spot_col in ring[: len(ring) % 10]:
        data[:, spot_row, spot_col] = NODATA
    valid = ring[len(ring) % 10 :]
    chosen = valid[: len(valid) * 9 // 10 + extra]
    zones = [
        box(WEST + c * 10 + 2, NORTH - r * 10 - 8, WEST + c * 10 + 8, NORTH - r * 10 - 2)
        for r, c in chosen
    ]

    result = compute_features(raster(tmp_path, data), zones, ids, easting, northing)

    used = np.zeros((SIZE, SIZE), dtype=np.bool_)
    kept = valid if unexcluded else valid[len(chosen) :]
    used[kept[:, 0], kept[:, 1]] = True
    np.testing.assert_allclose(result.ring[0], unit(data, used), rtol=0, atol=1e-12)
    assert result.stats.zone_not_excluded_cells == unexcluded
    assert result.stats.zone_pixel_share == pytest.approx(len(chosen) / len(valid), abs=1e-15)


def test_a_ring_without_values_is_an_error(tmp_path: Path) -> None:
    data = random_bands(SIZE, SIZE)
    ids, easting, northing = cells(1)
    data[:, ring_of(*center_pixel(int(easting[0]), int(northing[0])))] = NODATA

    with pytest.raises(EmbeddingError, match=f"둘레에 없는 격자 1칸.*0칸.*{ids[0]}"):
        compute_features(raster(tmp_path, data), [box(0, 0, 1, 1)], ids, easting, northing)


def test_a_cell_without_values_of_its_own_is_an_error(tmp_path: Path) -> None:
    data = random_bands(SIZE, SIZE)
    ids, easting, northing = cells(1)
    row, col = center_pixel(int(easting[0]), int(northing[0]))
    data[:, row - 10 : row + 11, col - 10 : col + 11] = NODATA  # 100m 격자 전체

    with pytest.raises(EmbeddingError, match="둘레에 없는 격자 0칸, 자기 칸에 없는 격자 1칸"):
        compute_features(raster(tmp_path, data), [box(0, 0, 1, 1)], ids, easting, northing)


def test_a_ring_reaching_outside_the_raster_is_an_error(tmp_path: Path) -> None:
    data = random_bands(SIZE, SIZE)
    ids, easting, northing = cells(1)

    with pytest.raises(EmbeddingError, match="벗어나는 격자가 1칸"):
        compute_features(raster(tmp_path, data), [], ids, easting - 900, northing)


def test_bands_with_different_nodata_are_refused(tmp_path: Path) -> None:
    data = random_bands(SIZE, SIZE)
    data[5, 0, 0] = NODATA
    ids, easting, northing = cells(1)

    with pytest.raises(EmbeddingError, match="자료 없음"):
        compute_features(raster(tmp_path, data), [], ids, easting, northing)


@pytest.mark.parametrize(
    "options",
    [{"bottom_up": True}, {"names": ("B00",) * 64}, {"crs": "EPSG:32651"}],
    ids=["bottom-up", "names", "crs"],
)
def test_a_raster_of_another_format_is_refused(tmp_path: Path, options: dict[str, Any]) -> None:
    data = random_bands(SIZE, SIZE)
    path = write_raster(tmp_path / "other.tif", data, west=WEST, north=NORTH, **options)

    with rasterio.open(path) as dataset, pytest.raises(EmbeddingError, match="형식"):
        features.read_grid(dataset)


def test_zones_are_read_as_polygons_in_the_embedding_crs(tmp_path: Path) -> None:
    x, y = aef.embedding_to_analysis(
        np.array([WEST, WEST + 500.0, WEST + 500.0, WEST]),
        np.array([NORTH - 500.0, NORTH - 500.0, NORTH, NORTH]),
    )
    square = Polygon(np.column_stack((x, y)))
    other = shapely.affinity.translate(square, 2_000, 0)
    path = tmp_path / "context.gpkg"
    gpd.GeoDataFrame(
        {"name": ["시험"]}, geometry=[MultiPolygon([square, other])], crs=5179
    ).to_file(path, layer="heritage", driver="GPKG")

    zones = features.load_zones(path)

    assert [zone.geom_type for zone in zones] == ["Polygon", "Polygon"]
    assert zones[0].bounds == pytest.approx((WEST, NORTH - 500, WEST + 500, NORTH), abs=1e-6)


def test_a_missing_or_foreign_zone_layer_is_an_error(tmp_path: Path) -> None:
    frame = gpd.GeoDataFrame({"name": ["시험"]}, geometry=[box(129, 35, 129.1, 35.1)], crs=4326)
    path = tmp_path / "context.gpkg"
    frame.to_file(path, layer="heritage", driver="GPKG")

    with pytest.raises(EmbeddingError, match="좌표계"):
        features.load_zones(path)
    with pytest.raises(EmbeddingError, match="읽을 수 없습니다"):
        features.load_zones(tmp_path / "none.gpkg")

"""원본에서 읽기, 작은 줌의 평균, 손실 없는 WebP."""

from pathlib import Path

import numpy as np
import pytest

from chigis.terrain import render
from chigis.terrain.errors import TerrainError
from chigis.terrain.result import TILE_SIZE
from tests.terrain import support


@pytest.fixture
def elevation(tmp_path: Path) -> render.Elevation:
    path = support.write_dem(tmp_path / "dem.tif", support.dem_values())
    return render.read_elevation(path)


def test_the_coverage_is_the_outer_edge_of_the_source(elevation: render.Elevation) -> None:
    assert elevation.coverage == pytest.approx(
        (support.WEST, support.NORTH - 60 * support.STEP, support.WEST + 80 * support.STEP, 35.9)
    )


def test_between_pixel_centres_the_height_is_bilinear(elevation: render.Elevation) -> None:
    generator = np.random.default_rng(2)
    lon = np.sort(generator.uniform(support.WEST + 0.001, support.WEST + 0.079, 40))
    lat = np.sort(generator.uniform(support.NORTH - 0.059, support.NORTH - 0.001, 30))[::-1]

    heights, covered = render.sample(elevation, lon, lat)

    assert covered.all()
    expected = support.plane(lon[None, :], lat[:, None])
    assert heights == pytest.approx(expected, abs=1e-3)


def test_the_outer_half_pixel_takes_the_edge_value(elevation: render.Elevation) -> None:
    lon = np.array([support.WEST + 0.0001, support.WEST + 0.0799])
    lat = np.array([support.NORTH - 0.0001, support.NORTH - 0.0599])

    heights, covered = render.sample(elevation, lon, lat)

    assert covered.all()
    centres_lon, centres_lat = support.pixel_centres()
    edges = support.plane(centres_lon[[0, -1]][None, :], centres_lat[[0, -1]][:, None])
    assert heights == pytest.approx(edges, abs=1e-3)


def test_places_outside_the_source_are_zero(elevation: render.Elevation) -> None:
    lon = np.array([support.WEST - 0.01, support.WEST + 0.04, support.WEST + 0.09])
    lat = np.array([support.NORTH + 0.01, support.NORTH - 0.03, support.NORTH - 0.07])

    heights, covered = render.sample(elevation, lon, lat)

    assert covered.tolist() == [[False] * 3, [False, True, False], [False] * 3]
    assert heights[~covered].tolist() == [0.0] * 8
    assert heights[1, 1] > 0


def test_a_hole_in_the_source_is_not_covered(tmp_path: Path) -> None:
    values = support.dem_values()
    values[30, 40] = -9999.0
    path = support.write_dem(tmp_path / "dem.tif", values, nodata=-9999.0)
    # 화소 중심에서 1/4 화소 벗어난 자리라 둘레의 네 화소를 모두 읽는다.
    near = np.array([38, 39, 40, 41])
    lon = support.WEST + (near + 0.75) * support.STEP
    lat = support.NORTH - (near - 10 + 0.75) * support.STEP

    heights, covered = render.sample(render.read_elevation(path), lon, lat)

    # 빈 화소(30, 40)를 읽는 자리만 덮지 않은 것이 된다.
    hole = np.array([False, True, True, False])
    assert np.array_equal(covered, ~np.outer(hole, hole))
    assert (heights[~covered] == 0.0).all()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"crs": "EPSG:5179"}, "좌표계"),
        ({"values": np.full((4, 4), 5000.0, dtype=np.float32)}, "표고로 볼 수 없는"),
        ({"values": np.zeros((4, 4), dtype=np.int16)}, "실수형"),
    ],
)
def test_a_source_that_is_not_elevation_is_refused(
    change: dict[str, object], message: str, tmp_path: Path
) -> None:
    arguments: dict[str, object] = {"values": support.dem_values()} | change
    path = support.write_dem(tmp_path / "dem.tif", **arguments)  # type: ignore[arg-type]

    with pytest.raises(TerrainError, match=message):
        render.read_elevation(path)


def test_a_smaller_zoom_is_the_average_of_the_four_tiles_below() -> None:
    generator = np.random.default_rng(3)
    first = generator.uniform(-5, 900, (TILE_SIZE, TILE_SIZE))
    third = generator.uniform(-5, 900, (TILE_SIZE, TILE_SIZE))
    # (2, 6)과 (3, 7)만 있다. 없는 (3, 6), (2, 7)은 0m다.
    parents = render.parent_level({(2, 6): first, (3, 7): third})

    assert list(parents) == [(1, 3)]
    parent = parents[(1, 3)]
    half = TILE_SIZE // 2
    block = first.reshape(half, 2, half, 2).mean(axis=(1, 3))
    assert parent[:half, :half] == pytest.approx(block)
    assert parent[half:, half:] == pytest.approx(third.reshape(half, 2, half, 2).mean(axis=(1, 3)))
    assert parent[:half, half:].max() == 0
    assert parent[half:, :half].max() == 0


def test_the_average_of_a_partly_empty_tile_counts_the_empty_pixels_as_zero() -> None:
    values = np.zeros((TILE_SIZE, TILE_SIZE))
    values[0, 0] = 100.0  # 2×2 가운데 하나만 값이 있다.

    parent = render.parent_level({(0, 0): values})[(0, 0)]

    assert parent[0, 0] == 25.0


def test_webp_keeps_every_colour() -> None:
    generator = np.random.default_rng(4)
    rgb = generator.integers(0, 256, (3, TILE_SIZE, TILE_SIZE), dtype=np.uint8)

    restored = render.decode_webp(render.encode_webp(rgb))

    assert np.array_equal(restored, rgb)


def test_a_tile_that_does_not_read_back_stops_the_run(
    elevation: render.Elevation, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = render.decode_webp
    monkeypatch.setattr(render, "decode_webp", lambda content: real(content) ^ 1)

    with pytest.raises(TerrainError, match="다릅니다"):
        render.render(elevation, lambda line: None)

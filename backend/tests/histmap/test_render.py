"""타일 그리기: 도엽 두 장의 이음, 여백 가리기, 면 자르기, 줄이기, WebP."""

import math

import numpy as np
import pytest
from shapely.geometry import Polygon

from chigis.histmap.georef import lonlat_to_mercator, tokyo_to_wgs84
from chigis.histmap.render import (
    TILE_SIZE,
    Tile,
    encode,
    parent_level,
    render_tile,
    tile_span,
    tiles_over,
)
from tests.histmap.support import (
    EAST,
    EAST_SHEET,
    MIDDLE,
    NORTH,
    SOUTH,
    WEST,
    WEST_GRAYS,
    WEST_SHEET,
    fake_image,
    read_bands,
)

ZOOM = 14
SHEETS = (WEST_SHEET, EAST_SHEET)
IMAGES = [fake_image(WEST_GRAYS), fake_image((170, 200))]


def mercator_polygon(west: float, south: float, east: float, north: float) -> Polygon:
    """도쿄 측지계 상자를 화면 좌표의 면으로."""
    lon = np.array([west, east, east, west])
    lat = np.array([south, south, north, north])
    x, y = lonlat_to_mercator(*tokyo_to_wgs84(lon, lat))
    return Polygon(zip(x, y, strict=True))


def tile_pixel(tokyo_lon: float, tokyo_lat: float) -> tuple[tuple[int, int], int, int]:
    """도쿄 경위도의 점이 놓이는 (타일, 열, 행). 웹 지도의 표준 식."""
    lon, lat = tokyo_to_wgs84(np.array([tokyo_lon]), np.array([tokyo_lat]))
    scale = 2**ZOOM * TILE_SIZE
    x = (float(lon[0]) + 180) / 360 * scale
    y = (1 - math.asinh(math.tan(math.radians(float(lat[0])))) / math.pi) / 2 * scale
    return (int(x // TILE_SIZE), int(y // TILE_SIZE)), int(x % TILE_SIZE), int(y % TILE_SIZE)


def render_all(visible: Polygon) -> dict[tuple[int, int], Tile]:
    positions = tiles_over(visible.bounds, ZOOM)
    made = {p: render_tile(p, ZOOM, visible, SHEETS, IMAGES) for p in positions}
    return {position: tile for position, tile in made.items() if tile is not None}


def value_at(tiles: dict[tuple[int, int], Tile], lon: float, lat: float) -> tuple[int, int]:
    position, column, row = tile_pixel(lon, lat)
    tile = tiles.get(position)
    if tile is None:
        return 0, 0
    return int(tile.gray[row, column]), int(tile.alpha[row, column])


def test_each_side_of_the_join_reads_its_own_sheet_without_margins() -> None:
    tiles = render_all(mercator_polygon(WEST - 0.002, SOUTH - 0.002, EAST + 0.002, NORTH + 0.002))

    gray = np.concatenate([t.gray[t.alpha > 0] for t in tiles.values()])
    # 검은 여백(0)과 도곽선(20)은 어디에도 없고, 두 도엽의 밝기 범위 밖 값도 없다.
    assert gray.min() >= 95
    assert gray.max() <= 215
    middle_lat = (SOUTH + NORTH) / 2
    for offset in (0.00005, 0.0002, 0.001, 0.004):
        west_value, west_alpha = value_at(tiles, MIDDLE - offset, middle_lat)
        east_value, east_alpha = value_at(tiles, MIDDLE + offset, middle_lat)
        assert (west_alpha, east_alpha) == (255, 255)
        assert west_value <= 150
        assert east_value >= 160


def test_the_join_has_no_gap() -> None:
    tiles = render_all(mercator_polygon(WEST + 0.001, SOUTH + 0.001, EAST - 0.001, NORTH - 0.001))

    for step in range(-40, 41):
        lon = MIDDLE + step * 0.000005
        for lat in (SOUTH + 0.002, (SOUTH + NORTH) / 2, NORTH - 0.002):
            assert value_at(tiles, lon, lat)[1] == 255, (step, lat)


def test_outside_the_sheets_and_the_region_is_transparent() -> None:
    visible = mercator_polygon(WEST - 0.003, SOUTH + 0.002, EAST + 0.003, NORTH - 0.002)
    tiles = render_all(visible)

    assert value_at(tiles, WEST - 0.001, SOUTH + 0.005)[1] == 0  # 도엽 밖
    assert value_at(tiles, EAST + 0.001, SOUTH + 0.005)[1] == 0
    assert value_at(tiles, WEST + 0.005, SOUTH + 0.001)[1] == 0  # 면 밖
    assert value_at(tiles, WEST + 0.005, SOUTH + 0.005)[1] == 255


def test_a_tile_with_nothing_to_draw_is_left_out() -> None:
    visible = mercator_polygon(WEST, SOUTH, EAST, NORTH)

    assert render_tile((0, 0), ZOOM, visible, SHEETS, IMAGES) is None
    far = mercator_polygon(EAST + 0.01, SOUTH, EAST + 0.02, NORTH)
    assert render_all(far) == {}


def test_tiles_over_covers_the_bounds() -> None:
    span = tile_span(ZOOM)

    positions = tiles_over((0.5 * span, -1.5 * span, 2.5 * span, -0.5 * span), ZOOM)

    half = 2 ** (ZOOM - 1)
    assert positions == [(x, y) for y in (half, half + 1) for x in (half, half + 1, half + 2)]


def test_a_parent_tile_averages_the_opaque_pixels_only() -> None:
    gray = np.full((TILE_SIZE, TILE_SIZE), 200, dtype=np.uint8)
    alpha = np.zeros_like(gray)
    alpha[:, ::2] = 255  # 왼쪽 열만 불투명
    gray[:, 1::2] = 0  # 투명한 화소의 값은 평균에 들어가지 않는다

    parents = parent_level({(2, 4): Tile(gray, alpha)})

    assert list(parents) == [(1, 2)]
    parent = parents[(1, 2)]
    half = TILE_SIZE // 2
    assert set(np.unique(parent.gray[:half, :half])) == {200}
    assert set(np.unique(parent.alpha[:half, :half])) == {128}
    assert parent.alpha[half:, :].max() == 0
    assert parent.alpha[:, half:].max() == 0


def test_a_parent_with_only_transparent_children_is_left_out() -> None:
    empty = np.zeros((TILE_SIZE, TILE_SIZE), dtype=np.uint8)

    assert parent_level({(0, 0): Tile(empty, empty)}) == {}


@pytest.mark.parametrize("transparent", [False, True])
def test_webp_keeps_alpha_only_when_needed(transparent: bool) -> None:
    gray = np.tile(np.arange(TILE_SIZE, dtype=np.uint8), (TILE_SIZE, 1))
    alpha = np.full_like(gray, 255)
    if transparent:
        alpha[: TILE_SIZE // 2] = 0

    bands = read_bands(encode(Tile(gray, alpha), 80))

    assert bands.shape == (4 if transparent else 3, TILE_SIZE, TILE_SIZE)
    assert np.abs(bands[0, -1].astype(int) - gray[-1].astype(int)).mean() < 6
    if transparent:
        assert bands[3, : TILE_SIZE // 2].max() == 0
        assert bands[3, TILE_SIZE // 2 :].min() == 255

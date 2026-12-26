"""시험판의 타일: 옮기지 않으면 P1과 같고, 옮기면 따라 움직이며, 도곽 밖은 안으로 당긴다."""

import math
from dataclasses import replace

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

from chigis.georef import corners
from chigis.georef.tiles import ShiftGrid, mover, pull_inside, shift_grid
from chigis.histmap.georef import NOT_DRAWN, Located, lonlat_to_mercator
from chigis.histmap.render import Gray, Position, Tile, render_tile, tiles_over
from chigis.histmap.sheets import Extension, Sheet
from tests.georef.support import MARGIN, contour_image, make_sheet

ZOOM = 14


def box_over(sheet: Sheet, low: float, high: float) -> BaseGeometry:
    """도곽의 (low, low)–(high, high) 비율 상자를 덮는 화면 좌표 상자."""
    width = sheet.top_right[0] - sheet.top_left[0]
    height = sheet.bottom_left[1] - sheet.top_left[1]
    pixels = np.array(
        [
            [sheet.top_left[0] + width * u, sheet.top_left[1] + height * v]
            for u in (low, high)
            for v in (low, high)
        ]
    )
    lonlat = corners.to_lonlat(sheet, pixels)
    x, y = lonlat_to_mercator(lonlat[:, 0], lonlat[:, 1])
    return shapely.box(x.min(), y.min(), x.max(), y.max())


def render(
    sheet: Sheet, image: Gray, visible: BaseGeometry, grid: ShiftGrid | None
) -> dict[Position, Tile]:
    move = None if grid is None else mover([sheet], [grid])
    tiles = {}
    for position in tiles_over(visible.bounds, ZOOM):
        tile = render_tile(position, ZOOM, visible, [sheet], [image], move=move)
        if tile is not None:
            tiles[position] = tile
    assert tiles
    return tiles


def constant(sheet: Sheet, dx: float, dy: float) -> ShiftGrid:
    d = np.full((2, 2, 2), 0.0)
    d[..., 0], d[..., 1] = dx, dy
    return ShiftGrid(0.0, 0.0, d)


def assert_same(first: dict[Position, Tile], second: dict[Position, Tile]) -> None:
    assert first.keys() == second.keys()
    for position, tile in first.items():
        assert np.array_equal(tile.alpha, second[position].alpha)
        assert np.array_equal(tile.gray, second[position].gray)


def test_moving_by_nothing_draws_the_same_tiles_as_the_current_method() -> None:
    sheet = make_sheet("zz000zz0001", 400, 400)
    image = contour_image(sheet)
    visible = box_over(sheet, 0.0, 1.0)

    assert_same(
        render(sheet, image, visible, None), render(sheet, image, visible, constant(sheet, 0, 0))
    )


def test_moving_the_pixels_is_the_same_as_reading_a_moved_picture() -> None:
    sheet = make_sheet("zz000zz0001", 400, 400)
    image = contour_image(sheet)
    visible = box_over(sheet, 0.2, 0.8)
    # out[y, x] = image[y - 6, x + 10]: 옮긴 화소를 읽는 것과 같은 그림.
    moved = np.roll(image, shift=(6, -10), axis=(0, 1))

    assert_same(
        render(sheet, image, visible, constant(sheet, 10, -6)), render(sheet, moved, visible, None)
    )
    assert not np.array_equal(
        next(iter(render(sheet, image, visible, None).values())).gray,
        next(iter(render(sheet, image, visible, constant(sheet, 10, -6)).values())).gray,
    )


def test_pixels_moved_outside_the_neatline_are_pulled_in_and_never_show_the_margin() -> None:
    sheet = make_sheet("zz000zz0001", 400, 400)
    image = np.zeros(sheet.size[::-1], dtype=np.uint8)
    image[MARGIN : MARGIN + 401, MARGIN : MARGIN + 401] = 200
    visible = box_over(sheet, 0.0, 1.0)

    for dx, dy in [(10_000, 0), (-10_000, 0), (0, 10_000), (0, -10_000)]:
        for tile in render(sheet, image, visible, constant(sheet, dx, dy)).values():
            assert np.all(tile.gray[tile.alpha > 0] == 200), (dx, dy)


def test_the_east_extension_is_read_up_to_its_own_end() -> None:
    plain = make_sheet("zz000zz0001", 400, 400)
    sheet = replace(plain, extension=Extension(max_px=50, steps=((250, math.inf), (350, 520))))
    x = np.array([9999.0, 9999.0, 9999.0, 0.0, 200.0])
    y = np.array([200.0, 300.0, 400.0, 300.0, 9999.0])

    pulled_x, pulled_y = pull_inside(sheet, x, y)

    # 동쪽 도곽선은 500, 안쪽 가장자리는 2화소 안.
    assert pulled_x.tolist() == [550.0, 520.0, 498.0, 102.0, 200.0]
    assert pulled_y.tolist() == [200.0, 300.0, 400.0, 300.0, 498.0]


def test_the_grid_moves_opposite_to_a_shifted_mapping() -> None:
    sheet = make_sheet("zz000zz0001", 400, 400)
    shift = np.array([7.0, -3.0])

    grid = shift_grid(sheet, lambda p: corners.to_ground(sheet, p + shift))

    assert np.allclose(grid.d, -shift, atol=0.02)
    dx, dy = grid.at(np.array([150.0, 350.5]), np.array([200.0, 420.25]))
    assert np.allclose(dx, -7, atol=0.02)
    assert np.allclose(dy, 3, atol=0.02)


def test_points_that_are_not_drawn_stay_where_they_are() -> None:
    sheet = make_sheet("zz000zz0001", 400, 400)
    located = Located(
        np.array([0, NOT_DRAWN], dtype=np.int8), np.array([200.0, 0.0]), np.array([200.0, 0.0])
    )

    moved = mover([sheet], [constant(sheet, 5, 5)])(located)

    assert moved.sheet.tolist() == [0, NOT_DRAWN]
    assert moved.x.tolist() == [205.0, 0.0]
    assert moved.y.tolist() == [205.0, 0.0]
    assert located.x.tolist() == [200.0, 0.0]

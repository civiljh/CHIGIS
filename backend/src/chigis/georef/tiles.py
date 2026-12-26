"""자동 맞춤 시험판의 타일. P1과 같은 줌·범위·마스크·화질이며 읽는 화소만 옮긴다.

옮기는 양은 도엽마다 32화소 격자에서 `T(p') = corners(p)`인 p'를 찾아 d = p' − p로 두고, 사이는
쌍선형으로 채운다. 도엽 고르기는 P1의 `locate` 그대로다. 옮긴 화소가 도곽선(동쪽 연장이 있는
도엽은 연장 범위) 밖이면 안쪽 가장자리로 당긴다.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.georef import corners
from chigis.georef.transforms import Mapping, invert
from chigis.histmap.georef import Located
from chigis.histmap.render import MAX_ZOOM, Gray, Position, Tile, render_tile, tiles_over
from chigis.histmap.sheets import Sheet

FloatArray = NDArray[np.float64]
Move = Callable[[Located], Located]

GRID_PX: Final = 32
_PROGRESS_EVERY: Final = 100


@dataclass(frozen=True, eq=False)
class ShiftGrid:
    """격자점 (x0 + 32i, y0 + 32j)에서의 옮기는 양. `d[j, i]`는 (dx, dy)다."""

    x0: float
    y0: float
    d: FloatArray

    def at(self, x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray]:
        """(x, y)마다 옮기는 양. 격자 밖은 가장자리 값이다."""
        rows, columns = self.d.shape[:2]
        across = np.clip((x - self.x0) / GRID_PX, 0, columns - 1)
        down = np.clip((y - self.y0) / GRID_PX, 0, rows - 1)
        left = np.minimum(across.astype(np.int64), columns - 2)
        top = np.minimum(down.astype(np.int64), rows - 2)
        right_share = (across - left)[..., None]
        low_share = (down - top)[..., None]
        upper = self.d[top, left] * (1 - right_share) + self.d[top, left + 1] * right_share
        lower = self.d[top + 1, left] * (1 - right_share) + self.d[top + 1, left + 1] * right_share
        value = upper * (1 - low_share) + lower * low_share
        return value[..., 0], value[..., 1]


def shift_grid(sheet: Sheet, mapping: Mapping) -> ShiftGrid:
    """`mapping`(화소 → m)이 지금 방식의 자리를 만드는 화소를 격자에서 찾는다.

    역변환이 모이지 않으면 `InverseError`다.
    """
    xs, ys = zip(
        sheet.top_left, sheet.top_right, sheet.bottom_left, sheet.bottom_right, strict=True
    )
    beyond = sheet.extension.max_px if sheet.extension is not None else 0.0
    x0, y0 = min(xs) - GRID_PX, min(ys) - GRID_PX
    across = np.arange(x0, max(xs) + beyond + 2 * GRID_PX, GRID_PX, dtype=np.float64)
    down = np.arange(y0, max(ys) + 2 * GRID_PX, GRID_PX, dtype=np.float64)
    grid_x, grid_y = np.meshgrid(across, down)
    pixels = np.column_stack([grid_x.ravel(), grid_y.ravel()])
    moved = invert(mapping, corners.to_ground(sheet, pixels), pixels, corners.affine_of(sheet))
    return ShiftGrid(float(x0), float(y0), (moved - pixels).reshape(*grid_x.shape, 2))


def _between(start: float, end: float, at: FloatArray, low: float, high: float) -> FloatArray:
    """`at`이 low → high로 갈 때 start → end로 가는 직선."""
    return np.asarray(start + (end - start) * (at - low) / (high - low), dtype=np.float64)


def pull_inside(sheet: Sheet, x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray]:
    """도곽선의 안쪽 가장자리(직선 + inset) 밖으로 나간 화소를 당긴다."""
    tl, tr, bl, br = sheet.top_left, sheet.top_right, sheet.bottom_left, sheet.bottom_right
    inset = sheet.inset
    top = _between(tl[1], tr[1], x, tl[0], tr[0]) + inset.top
    bottom = _between(bl[1], br[1], x, bl[0], br[0]) - inset.bottom
    y = np.clip(y, top, bottom)
    left = _between(tl[0], bl[0], y, tl[1], bl[1]) + inset.left
    neatline = _between(tr[0], br[0], y, tr[1], br[1])
    limit = corners.row_limit(sheet, y)
    # 동쪽 도곽선 밖으로 이어지는 줄은 연장 끝까지 읽는다.
    right = np.where(limit > neatline + 1e-9, limit, neatline - inset.right)
    return np.clip(x, left, right), y


def mover(sheets: Sequence[Sheet], grids: Sequence[ShiftGrid]) -> Move:
    """`render_tile`에 넘기는 함수: `locate`가 고른 화소를 옮긴다."""

    def move(located: Located) -> Located:
        x, y = located.x.copy(), located.y.copy()
        for number, (sheet, grid) in enumerate(zip(sheets, grids, strict=True)):
            here = located.sheet == number
            if not here.any():
                continue
            dx, dy = grid.at(located.x[here], located.y[here])
            x[here], y[here] = pull_inside(sheet, located.x[here] + dx, located.y[here] + dy)
        return Located(located.sheet, x, y)

    return move


def draw_tiles(
    visible: BaseGeometry,
    sheets: Sequence[Sheet],
    images: Sequence[Gray],
    move: Move,
    report: Callable[[str], None],
) -> dict[Position, Tile]:
    """가장 큰 줌의 타일. 그릴 것이 없으면 빈 사전이다."""
    positions = tiles_over(visible.bounds, MAX_ZOOM)
    report(f"줌 {MAX_ZOOM} 타일을 그립니다(살펴볼 칸 {len(positions):,}개).")
    tiles: dict[Position, Tile] = {}
    for number, position in enumerate(positions, start=1):
        tile = render_tile(position, MAX_ZOOM, visible, sheets, images, move=move)
        if tile is not None:
            tiles[position] = tile
        if number % _PROGRESS_EVERY == 0:
            report(f"  {number:,}/{len(positions):,}칸, 타일 {len(tiles):,}개")
    return tiles

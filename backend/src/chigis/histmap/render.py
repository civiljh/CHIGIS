"""화면 좌표(EPSG:3857)의 512px 타일을 만든다.

가장 큰 줌은 목적 화소 중심(2×2 나눠 평균)에서 거꾸로 원본 화소를 찾는다: 3857 → 경위도 → 도쿄
측지계 → 도엽 화소. 작은 줌은 큰 줌 2×2를 불투명도로 가중해 평균해 만든다. 그래서 가는 선이 끊기지
않고 경계에 어두운 테두리가 생기지 않는다. 회색 그림이라 색은 넣지 않는다.
"""

import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import shapely
from numpy.typing import NDArray
from rasterio.errors import NotGeoreferencedWarning
from rasterio.features import rasterize
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from shapely.geometry.base import BaseGeometry

from chigis.histmap.georef import (
    MERCATOR_HALF,
    NOT_DRAWN,
    Located,
    locate,
    mercator_to_lonlat,
    wgs84_to_tokyo,
)
from chigis.histmap.sheets import Sheet

TILE_SIZE: Final = 512
MIN_ZOOM: Final = 9
MAX_ZOOM: Final = 14
_SUPERSAMPLE: Final = 2
_WHITE: Final = 255

Gray = NDArray[np.uint8]
Position = tuple[int, int]
"""타일의 (x, y)."""


@dataclass(frozen=True, eq=False)
class Tile:
    gray: Gray
    alpha: Gray
    """0은 투명, 255는 불투명."""


def tile_span(zoom: int) -> float:
    """타일 한 변의 길이(화면 좌표 m)."""
    return 2 * MERCATOR_HALF / (1 << zoom)


def tiles_over(bounds: tuple[float, float, float, float], zoom: int) -> list[Position]:
    """화면 좌표 범위 (min x, min y, max x, max y)에 걸치는 타일."""
    span = tile_span(zoom)
    west, south, east, north = bounds
    columns = range(int((west + MERCATOR_HALF) // span), int((east + MERCATOR_HALF) // span) + 1)
    rows = range(int((MERCATOR_HALF - north) // span), int((MERCATOR_HALF - south) // span) + 1)
    return [(x, y) for y in rows for x in columns]


def _bilinear(image: Gray, x: NDArray[np.float64], y: NDArray[np.float64]) -> NDArray[np.float32]:
    """화소 (x, y)는 배열의 [y, x] 화소 중심이다. 그림 밖은 가장자리 값을 쓴다."""
    height, width = image.shape
    left = np.clip(np.floor(x).astype(np.int64), 0, width - 2)
    top = np.clip(np.floor(y).astype(np.int64), 0, height - 2)
    across = np.clip(x - left, 0.0, 1.0).astype(np.float32)
    down = np.clip(y - top, 0.0, 1.0).astype(np.float32)
    upper = image[top, left] * (1 - across) + image[top, left + 1] * across
    lower = image[top + 1, left] * (1 - across) + image[top + 1, left + 1] * across
    return np.asarray(upper * (1 - down) + lower * down, dtype=np.float32)


def render_tile(
    position: Position,
    zoom: int,
    visible: BaseGeometry,
    sheets: Sequence[Sheet],
    images: Sequence[Gray],
    *,
    move: Callable[[Located], Located] | None = None,
) -> Tile | None:
    """원본에서 바로 그린 타일. 그릴 것이 없으면 None. `visible`은 화면 좌표의 면이다.

    `move`를 주면 도엽을 고른 뒤 읽을 화소를 옮긴다(자동 위치 맞춤 시험판). 도엽 번호는 바꾸지
    않아야 한다.
    """
    x, y = position
    span = tile_span(zoom)
    size = TILE_SIZE * _SUPERSAMPLE
    step = span / size
    left = -MERCATOR_HALF + x * span
    top = MERCATOR_HALF - y * span
    clipped = shapely.clip_by_rect(visible, left, top - span, left + span, top)
    if clipped.is_empty:
        return None
    mask = rasterize(
        [(clipped, 1)],
        out_shape=(size, size),
        transform=Affine(step, 0.0, left, 0.0, -step, top),
        fill=0,
        dtype="uint8",
    )
    rows, columns = np.nonzero(mask)
    if rows.size == 0:
        return None
    lon, lat = mercator_to_lonlat(left + (columns + 0.5) * step, top - (rows + 0.5) * step)
    located = locate(sheets, *wgs84_to_tokyo(lon, lat))
    if move is not None:
        located = move(located)
    drawn = located.sheet != NOT_DRAWN
    if not drawn.any():
        return None
    values = np.zeros(rows.size, dtype=np.float32)
    for number, image in enumerate(images):
        here = located.sheet == number
        values[here] = _bilinear(image, located.x[here], located.y[here])
    sums = np.zeros((size, size), dtype=np.float32)
    cover = np.zeros((size, size), dtype=np.uint8)
    sums[rows[drawn], columns[drawn]] = values[drawn]
    cover[rows[drawn], columns[drawn]] = 1
    blocks = (TILE_SIZE, _SUPERSAMPLE, TILE_SIZE, _SUPERSAMPLE)
    total = sums.reshape(blocks).sum(axis=(1, 3))
    count = cover.reshape(blocks).sum(axis=(1, 3), dtype=np.uint8)
    gray = np.rint(total / np.maximum(count, 1)).astype(np.uint8)
    alpha = np.rint(count * (_WHITE / _SUPERSAMPLE**2)).astype(np.uint8)
    return Tile(gray, alpha)


def _parent(children: Mapping[Position, Tile], position: Position) -> Tile | None:
    """아래 줌의 네 타일을 2×2씩 불투명도로 가중해 평균한다."""
    double = 2 * TILE_SIZE
    gray = np.zeros((double, double), dtype=np.uint32)
    alpha = np.zeros((double, double), dtype=np.uint32)
    x, y = position
    for down in (0, 1):
        for across in (0, 1):
            child = children.get((2 * x + across, 2 * y + down))
            if child is None:
                continue
            area = (
                slice(down * TILE_SIZE, (down + 1) * TILE_SIZE),
                slice(across * TILE_SIZE, (across + 1) * TILE_SIZE),
            )
            gray[area] = child.gray
            alpha[area] = child.alpha
    blocks = (TILE_SIZE, 2, TILE_SIZE, 2)
    weighted = (gray * alpha).reshape(blocks).sum(axis=(1, 3))
    weight = alpha.reshape(blocks).sum(axis=(1, 3))
    result_alpha = ((weight + 2) // 4).astype(np.uint8)
    if not result_alpha.any():
        return None
    result_gray = ((weighted + weight // 2) // np.maximum(weight, 1)).astype(np.uint8)
    return Tile(result_gray, result_alpha)


def parent_level(children: Mapping[Position, Tile]) -> dict[Position, Tile]:
    """한 줌 위의 타일들."""
    wanted = sorted({(x // 2, y // 2) for x, y in children}, key=lambda p: (p[1], p[0]))
    made = ((position, _parent(children, position)) for position in wanted)
    return {position: tile for position, tile in made if tile is not None}


def encode(tile: Tile, quality: int) -> bytes:
    """WebP. 모두 불투명하면 알파를 빼고, 투명한 곳의 밝기는 보이는 곳의 평균으로 채운다
    (압축할 때 검정이 가장자리로 번지지 않게)."""
    visible = tile.alpha > 0
    if visible.all() and (tile.alpha == _WHITE).all():
        bands = np.stack([tile.gray] * 3)
    else:
        fill = np.uint8(np.rint(tile.gray[visible].mean()))
        gray = np.where(visible, tile.gray, fill)
        bands = np.stack([gray, gray, gray, tile.alpha])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with MemoryFile() as memory:
            with memory.open(
                driver="WEBP",
                width=TILE_SIZE,
                height=TILE_SIZE,
                count=len(bands),
                dtype="uint8",
                QUALITY=quality,
            ) as target:
                target.write(bands)
            return bytes(memory.read())

"""원본 표고를 화면 좌표(EPSG:3857)의 256px 타일(줌 8–12)로 바꾼다.

가장 큰 줌은 화소 가운데의 높이를 원본에서 양선형으로 읽는다. 원본 가장자리의 반 화소 안은
가장자리 값을 쓴다. 원본보다 잘게 만들지 않는다(줌 12의 화소는 경주에서 약 31m). 작은 줌은 큰 줌의
2×2 평균이며, 높이(m)로 평균한 뒤에 색에 담는다. 자료가 덮지 않은 화소는 0m이고 평균에도 0m로
들어간다. 원본이 덮는 네모와 겹치는 타일만 만든다.
"""

import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import rasterio
import rasterio.errors
from numpy.typing import NDArray
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile

from chigis.geo.crs import EXCHANGE_CRS, EXCHANGE_EPSG
from chigis.geo.features import ELEVATION_PLAUSIBLE_RANGE_M
from chigis.histmap.georef import MERCATOR_HALF, lonlat_to_mercator, mercator_to_lonlat
from chigis.histmap.pmtiles import Bounds, TileKey
from chigis.histmap.render import Position, tile_span, tiles_over
from chigis.terrain.encoding import decode, encode, quarters
from chigis.terrain.errors import TerrainError
from chigis.terrain.result import TILE_SIZE

MIN_ZOOM: Final = 8
MAX_ZOOM: Final = 12

FloatArray = NDArray[np.float64]
BoolArray = NDArray[np.bool_]
Report = Callable[[str], None]


@dataclass(frozen=True, eq=False)
class Elevation:
    """원본 표고(EPSG:4326). `values[0, 0]`이 북서쪽 화소이고 값이 없는 화소는 NaN이다."""

    values: FloatArray
    west: float
    north: float
    step_x: float
    step_y: float

    @property
    def coverage(self) -> Bounds:
        """(west, south, east, north), 도. 화소의 바깥 변까지."""
        height, width = self.values.shape
        east = self.west + width * self.step_x
        return (self.west, self.north - height * self.step_y, east, self.north)


@dataclass(frozen=True, eq=False)
class Rendered:
    tiles: dict[TileKey, bytes]
    """(z, x, y) → 손실 없는 WebP."""
    low: float
    high: float
    """자료가 덮은 화소(줌 12)의 높이(m)의 최솟값과 최댓값."""


def read_elevation(path: Path) -> Elevation:
    """EPSG:4326의 단일 밴드 실수 표고. 표고로 볼 수 없는 값이 있으면 멈춘다."""
    try:
        with rasterio.open(path) as dataset:
            if dataset.crs is None or dataset.crs.to_epsg() != EXCHANGE_EPSG:
                raise TerrainError(f"표고 자료의 좌표계가 {EXCHANGE_CRS}이 아닙니다: {path}")
            if dataset.count != 1 or not np.issubdtype(np.dtype(dataset.dtypes[0]), np.floating):
                raise TerrainError(f"표고 자료는 밴드 하나의 실수형이어야 합니다: {path}")
            transform = dataset.transform
            if transform.b or transform.d or transform.a <= 0 or transform.e >= 0:
                raise TerrainError(f"표고 자료가 북쪽이 위인 격자가 아닙니다: {path}")
            values = dataset.read(1).astype(np.float64)
            if dataset.nodata is not None:
                values[values == dataset.nodata] = np.nan
    except rasterio.errors.RasterioIOError as error:
        raise TerrainError(f"표고 자료를 열 수 없습니다: {path} ({error})") from error
    low, high = ELEVATION_PLAUSIBLE_RANGE_M
    if (np.isinf(values) | (values < low) | (values > high)).any():
        raise TerrainError(
            f"표고 자료에 표고로 볼 수 없는 값이 있습니다(허용 범위 {low:g}–{high:g}m): {path}"
        )
    return Elevation(values, transform.c, transform.f, transform.a, -transform.e)


def pixel_centres(position: Position, zoom: int) -> tuple[FloatArray, FloatArray]:
    """타일 화소 가운데의 경도(열마다)와 위도(행마다). 경도는 x에만, 위도는 y에만 달려 있다."""
    x, y = position
    span = tile_span(zoom)
    offsets = np.asarray((np.arange(TILE_SIZE) + 0.5) * (span / TILE_SIZE), dtype=np.float64)
    zeros = np.zeros(TILE_SIZE)
    lon, _ = mercator_to_lonlat(-MERCATOR_HALF + x * span + offsets, zeros)
    _, lat = mercator_to_lonlat(zeros, MERCATOR_HALF - y * span - offsets)
    return lon, lat


def sample(elevation: Elevation, lon: FloatArray, lat: FloatArray) -> tuple[FloatArray, BoolArray]:
    """`lat` × `lon` 자리의 높이(m)와 자료가 덮었는지. 덮지 않은 곳의 높이는 0m다."""
    west, south, east, north = elevation.coverage
    rows, cols = elevation.values.shape
    across = (lon - elevation.west) / elevation.step_x - 0.5
    down = (elevation.north - lat) / elevation.step_y - 0.5
    left = np.clip(np.floor(across), 0, cols - 1).astype(np.int64)
    top = np.clip(np.floor(down), 0, rows - 1).astype(np.int64)
    right = np.minimum(left + 1, cols - 1)
    bottom = np.minimum(top + 1, rows - 1)
    weight_x = np.clip(across - left, 0.0, 1.0)
    weight_y = np.clip(down - top, 0.0, 1.0)[:, None]
    upper = elevation.values[np.ix_(top, left)] * (1 - weight_x)
    upper += elevation.values[np.ix_(top, right)] * weight_x
    lower = elevation.values[np.ix_(bottom, left)] * (1 - weight_x)
    lower += elevation.values[np.ix_(bottom, right)] * weight_x
    heights = upper * (1 - weight_y) + lower * weight_y
    covered = ((lat >= south) & (lat <= north))[:, None] & ((lon >= west) & (lon <= east))
    covered &= np.isfinite(heights)
    return np.where(covered, heights, 0.0), covered


def base_level(elevation: Elevation) -> dict[Position, tuple[FloatArray, BoolArray]]:
    """줌 12의 타일마다 (높이, 덮었는지). 원본이 덮는 네모와 겹치는 타일이다."""
    west, south, east, north = elevation.coverage
    x, y = lonlat_to_mercator(np.array([west, east]), np.array([south, north]))
    bounds = (float(x[0]), float(y[0]), float(x[1]), float(y[1]))
    return {
        position: sample(elevation, *pixel_centres(position, MAX_ZOOM))
        for position in tiles_over(bounds, MAX_ZOOM)
    }


def _parent(children: Mapping[Position, FloatArray], position: Position) -> FloatArray:
    """아래 줌의 네 타일을 2×2씩 평균한다. 없는 타일은 0m다."""
    x, y = position
    double = np.zeros((2 * TILE_SIZE, 2 * TILE_SIZE))
    for down in (0, 1):
        for across in (0, 1):
            child = children.get((2 * x + across, 2 * y + down))
            if child is not None:
                rows = slice(down * TILE_SIZE, (down + 1) * TILE_SIZE)
                double[rows, across * TILE_SIZE : (across + 1) * TILE_SIZE] = child
    return np.asarray(double.reshape(TILE_SIZE, 2, TILE_SIZE, 2).mean(axis=(1, 3)))


def parent_level(children: Mapping[Position, FloatArray]) -> dict[Position, FloatArray]:
    """한 줌 위의 타일들(y, x 순서)."""
    wanted = sorted({(x // 2, y // 2) for x, y in children}, key=lambda p: (p[1], p[0]))
    return {position: _parent(children, position) for position in wanted}


def encode_webp(rgb: NDArray[np.uint8]) -> bytes:
    """(3, 256, 256)을 투명도 없는 손실 없는 WebP로."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with MemoryFile() as memory:
            with memory.open(
                driver="WEBP",
                width=TILE_SIZE,
                height=TILE_SIZE,
                count=3,
                dtype="uint8",
                LOSSLESS="YES",
            ) as target:
                target.write(rgb)
            return bytes(memory.read())


def decode_webp(content: bytes) -> NDArray[np.uint8]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with MemoryFile(content) as memory, memory.open() as source:
            return np.asarray(source.read(), dtype=np.uint8)


def _checked_tile(heights: FloatArray, key: TileKey) -> bytes:
    """타일 하나. 저장할 바이트를 다시 풀어 높이가 한 화소도 다르지 않은지 확인한다."""
    values = quarters(heights)
    content = encode_webp(encode(values))
    restored = decode_webp(content)
    if restored.shape[0] != 3 or not np.array_equal(decode(restored), values / 4):
        raise TerrainError(f"저장한 타일 {key}를 풀었더니 담은 높이와 다릅니다.")
    return content


def render(elevation: Elevation, report: Report) -> Rendered:
    """모든 줌의 타일."""
    base = base_level(elevation)
    covered = [heights[inside] for heights, inside in base.values() if inside.any()]
    if not covered:
        raise TerrainError("표고 자료가 덮는 화소가 하나도 없습니다.")
    stored = quarters(np.concatenate(covered)) / 4
    levels: dict[int, dict[Position, FloatArray]] = {
        MAX_ZOOM: {position: heights for position, (heights, _) in base.items()}
    }
    for zoom in range(MAX_ZOOM - 1, MIN_ZOOM - 1, -1):
        levels[zoom] = parent_level(levels[zoom + 1])
    tiles: dict[TileKey, bytes] = {}
    for zoom, level in sorted(levels.items()):
        for (x, y), heights in level.items():
            tiles[(zoom, x, y)] = _checked_tile(heights, (zoom, x, y))
        report(f"줌 {zoom} 타일 {len(level):,}개")
    return Rendered(tiles, float(stored.min()), float(stored.max()))

"""위성 임베딩에서 격자마다의 특징(둘레 값·자기 값)을 만든다.

- 둘레 값: 격자 중심이 들어 있는 화소를 가운데로, 화소 중심 사이의 거리가 150m 초과 500m
  이하인 화소의 평균. 자료 없음 화소와 지정·보호구역에 조금이라도 닿은 화소는 뺀다. 유효한 둘레
  화소의 90%를 넘게 구역이 차지하는 격자는 구역을 빼지 않고 평균한다.
- 자기 값: 화소 중심(EPSG:5179로 바꾼 좌표)이 그 100m 격자 안에 있는 화소의 평균.
  구역을 빼지 않는다.
- 원본 값 v는 sign(v)·(v/127.5)²다. sign(v)·v²는 정수이므로 합을 오차 없이 구한 뒤 127.5²와 화소
  수로 나누고, 평균 벡터를 길이 1로 맞춘다.

밴드를 하나씩 읽는다. 둘레의 합은 행 방향 누적합에서 원의 가로 토막을 빼서 구한다.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import isqrt
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pyogrio.errors
import rasterio
import rasterio.errors
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.embedding.errors import EmbeddingError
from chigis.geo.crs import ANALYSIS_EPSG
from chigis.ingest import aef
from chigis.mapdata.context import HERITAGE_LAYER

PIXEL_M: Final = aef.PIXEL_M
RING_INNER_M: Final = 150  # 이 거리보다 멀고
RING_OUTER_M: Final = 500  # 이 거리 이하
CELL_M: Final = 100
# 유효한 둘레 화소 가운데 구역 화소가 이 비율(분자/분모)을 넘는 격자는 구역을 빼지 않는다.
ZONE_SHARE_LIMIT: Final = (9, 10)
QUANTUM: Final = 127.5
# 메모리를 아끼려고 나눠 처리하는 크기. 결과에는 영향이 없다.
_STRIP_ROWS: Final = 128
_BOXES_AT_ONCE: Final = 50_000
# GDAL은 읽은 블록을 기본으로 물리 메모리의 5%까지 잡아 둔다. 밴드마다 한 번씩만 읽으므로 줄인다.
_GDAL_CACHE_BYTES: Final = 64 * 1024 * 1024

BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]
FloatArray = NDArray[np.float64]
Report = Callable[[str], None]


def _quiet(_message: str) -> None:
    pass


@dataclass(frozen=True)
class PixelGrid:
    """임베딩 래스터의 격자(EPSG:32652, 10m, 북쪽이 위)."""

    west: float
    north: float
    width: int
    height: int


@dataclass(frozen=True)
class FeatureStats:
    cells: int
    zone_not_excluded_cells: int
    """구역이 둘레의 90%를 넘어 빼지 않고 평균한 격자 수."""
    ring_valid_min: int
    """격자마다의 유효한(자료가 있는) 둘레 화소 수의 최솟값."""
    ring_valid_median: float
    zone_pixel_share: float
    """모든 격자의 유효한 둘레 화소 가운데 구역 화소의 비율."""


@dataclass(frozen=True, eq=False)
class EmbeddingFeatures:
    """점수 계산의 격자 순서와 같은 특징. 행마다 길이 1인 64차원 벡터다."""

    ring: FloatArray
    own: FloatArray
    stats: FeatureStats


def read_grid(dataset: Any) -> PixelGrid:
    """수집기가 만든 형식인지 확인하고 격자를 읽는다."""
    transform = dataset.transform
    wrong = (
        dataset.crs is None
        or dataset.crs.to_epsg() != aef.EMBEDDING_EPSG
        or (transform.a, transform.b, transform.d, transform.e) != (PIXEL_M, 0, 0, -PIXEL_M)
        or dataset.count != aef.BAND_COUNT
        or set(dataset.dtypes) != {"int8"}
        or set(dataset.nodatavals) != {aef.NODATA}
        or tuple(dataset.descriptions) != aef.BAND_NAMES
    )
    if wrong:
        raise EmbeddingError(
            f"임베딩 파일의 형식이 다릅니다: {dataset.name}. "
            f"`uv run chigis fetch --only {aef.AEF_ID}`로 받은 파일이어야 합니다."
        )
    return PixelGrid(transform.c, transform.f, dataset.width, dataset.height)


# --- 지정·보호구역 -------------------------------------------------------------------------------


def load_zones(context_path: Path) -> list[BaseGeometry]:
    """`context.gpkg`의 지정·보호구역 전체를 EPSG:32652의 면으로 읽는다."""
    try:
        frame = gpd.read_file(context_path, layer=HERITAGE_LAYER)
    except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as error:
        raise EmbeddingError(
            f"지정·보호구역을 읽을 수 없습니다: {context_path} ({error})"
        ) from error
    if frame.crs is None or frame.crs.to_epsg() != ANALYSIS_EPSG:
        raise EmbeddingError(f"지정·보호구역의 좌표계가 EPSG:{ANALYSIS_EPSG}이 아닙니다.")
    if len(frame) == 0 or frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise EmbeddingError(f"지정·보호구역이 없거나 빈 도형이 있습니다: {context_path}")
    moved = [aef.geometry_to_embedding(geometry) for geometry in frame.geometry]
    return list(shapely.get_parts(moved))


def zone_mask(zones: Sequence[BaseGeometry], grid: PixelGrid) -> BoolArray:
    """구역(EPSG:32652)에 조금이라도 닿은 화소. 화소 사각형과 면이 만나는지 그대로 검사한다."""
    mask = np.zeros((grid.height, grid.width), dtype=np.bool_)
    for polygon in zones:
        west, south, east, north = polygon.bounds
        # 화소 [c, c+1]·10m가 도형의 범위와 만나는 열·행의 범위
        col0 = max(0, int(np.ceil((west - grid.west) / PIXEL_M)) - 1)
        col1 = min(grid.width, int(np.floor((east - grid.west) / PIXEL_M)) + 1)
        row0 = max(0, int(np.ceil((grid.north - north) / PIXEL_M)) - 1)
        row1 = min(grid.height, int(np.floor((grid.north - south) / PIXEL_M)) + 1)
        if col0 >= col1 or row0 >= row1:
            continue
        shapely.prepare(polygon)
        step = max(1, _BOXES_AT_ONCE // (col1 - col0))
        for top in range(row0, row1, step):
            bottom = min(row1, top + step)
            cols, rows = np.meshgrid(np.arange(col0, col1), np.arange(top, bottom))
            boxes = shapely.box(
                grid.west + cols * PIXEL_M,
                grid.north - (rows + 1) * PIXEL_M,
                grid.west + (cols + 1) * PIXEL_M,
                grid.north - rows * PIXEL_M,
            )
            mask[top:bottom, col0:col1] |= shapely.intersects(polygon, boxes)
    return mask


# --- 둘레와 자기 칸 ------------------------------------------------------------------------------


def ring_runs() -> list[tuple[int, int, int]]:
    """둘레에 드는 화소의 가로 토막 (행 차이, 첫 열 차이, 끝 열 차이). 차이는 화소 수다."""
    reach = RING_OUTER_M // PIXEL_M
    inner, outer = (RING_INNER_M // PIXEL_M) ** 2, reach**2
    runs: list[tuple[int, int, int]] = []
    for row in range(-reach, reach + 1):
        far = isqrt(outer - row * row)
        rest = inner - row * row
        near = 0 if rest < 0 else isqrt(rest) + 1
        if near > far:
            continue
        if near == 0:
            runs.append((row, -far, far))
        else:
            runs += [(row, -far, -near), (row, near, far)]
    return runs


def _center_pixels(
    grid: PixelGrid, easting: IntArray, northing: IntArray
) -> tuple[IntArray, IntArray]:
    """격자 중심이 들어 있는 화소의 행·열. 둘레가 래스터 밖으로 나가면 멈춘다."""
    x, y = aef.analysis_to_embedding(
        np.asarray(easting, dtype=np.float64) + CELL_M / 2,
        np.asarray(northing, dtype=np.float64) + CELL_M / 2,
    )
    cols = np.floor((x - grid.west) / PIXEL_M).astype(np.int64)
    rows = np.floor((grid.north - y) / PIXEL_M).astype(np.int64)
    reach = RING_OUTER_M // PIXEL_M
    outside = (
        (rows < reach)
        | (rows >= grid.height - reach)
        | (cols < reach)
        | (cols >= grid.width - reach)
    )
    if outside.any():
        raise EmbeddingError(
            f"둘레가 임베딩 범위를 벗어나는 격자가 {int(outside.sum()):,}칸 있습니다. "
            f"`uv run chigis fetch --only {aef.AEF_ID} --force`로 다시 받으세요."
        )
    return rows, cols


def window_sums(
    values: NDArray[np.integer] | BoolArray,
    rows: IntArray,
    cols: IntArray,
    runs: Sequence[tuple[int, int, int]],
) -> IntArray:
    """각 (rows, cols) 화소를 가운데로 한 토막들의 합. 행마다의 누적합이 int32에 들어가야 한다."""
    height, width = values.shape
    cumulative = np.zeros((height, width + 1), dtype=np.int32)
    np.cumsum(values, axis=1, dtype=np.int32, out=cumulative[:, 1:])
    flat = cumulative.ravel()
    stride = width + 1
    base = rows * stride + cols
    total = np.zeros(rows.size, dtype=np.int64)
    for row, first, last in runs:
        start = base + row * stride
        total += flat.take(start + last + 1)
        total -= flat.take(start + first)
    return total


def own_pixels(
    grid: PixelGrid, easting: IntArray, northing: IntArray
) -> tuple[NDArray[np.int32], NDArray[np.int32]]:
    """100m 격자 안에 중심이 있는 화소의 (1차원 화소 번호, 격자 순번)."""
    east0, north0 = int(easting.min()), int(northing.min())
    if ((easting - east0) % CELL_M).any() or ((northing - north0) % CELL_M).any():
        raise EmbeddingError("격자 모서리가 100m 간격이 아닙니다.")
    columns = (easting - east0) // CELL_M
    lines = (northing - north0) // CELL_M
    lookup = np.full((int(lines.max()) + 1, int(columns.max()) + 1), -1, dtype=np.int64)
    lookup[lines, columns] = np.arange(easting.size)
    center_x = grid.west + (np.arange(grid.width) + 0.5) * PIXEL_M
    pixels: list[IntArray] = []
    cells: list[IntArray] = []
    for start in range(0, grid.height, _STRIP_ROWS):
        rows = np.arange(start, min(start + _STRIP_ROWS, grid.height))
        x, y = np.meshgrid(center_x, grid.north - (rows + 0.5) * PIXEL_M)
        east, north = aef.embedding_to_analysis(x.ravel(), y.ravel())
        column = np.floor((east - east0) / CELL_M).astype(np.int64)
        line = np.floor((north - north0) / CELL_M).astype(np.int64)
        inside = np.flatnonzero(
            (column >= 0) & (column < lookup.shape[1]) & (line >= 0) & (line < lookup.shape[0])
        )
        cell = lookup[line[inside], column[inside]]
        kept = cell >= 0
        pixels.append((start * grid.width + inside[kept]).astype(np.int32))
        cells.append(cell[kept].astype(np.int32))
    return np.concatenate(pixels), np.concatenate(cells)


# --- 계산 ----------------------------------------------------------------------------------------


def signed_squares(band: NDArray[np.int8]) -> NDArray[np.int32]:
    """sign(v)·v². 자료 없음은 0."""
    squares = band.astype(np.int32)
    squares *= np.abs(squares)
    squares[band == aef.NODATA] = 0
    return squares


def _require_values(cell_ids: Sequence[str], ring: IntArray, own: IntArray) -> None:
    empty = (ring == 0) | (own == 0)
    if not empty.any():
        return
    examples = ", ".join(cell_ids[int(row)] for row in np.flatnonzero(empty)[:5])
    raise EmbeddingError(
        f"임베딩 값이 있는 화소가 없는 격자가 있어 멈춥니다(값을 지어내지 않습니다). "
        f"둘레에 없는 격자 {int((ring == 0).sum()):,}칸, 자기 칸에 없는 격자 "
        f"{int((own == 0).sum()):,}칸. 예: {examples}"
    )


def _unit_rows(sums: FloatArray, counts: IntArray) -> FloatArray:
    means = sums / (counts[:, None] * QUANTUM**2)
    lengths = np.linalg.norm(means, axis=1, keepdims=True)
    if not (lengths > 0).all():
        raise EmbeddingError("평균 임베딩의 길이가 0인 격자가 있습니다.")
    return np.asarray(means / lengths, dtype=np.float64)


def compute_features(
    raster: Path,
    zones: Sequence[BaseGeometry],
    cell_ids: Sequence[str],
    easting: IntArray,
    northing: IntArray,
    report: Report = _quiet,
) -> EmbeddingFeatures:
    """`cell_ids` 순서의 격자마다 둘레 값과 자기 값을 만든다. `zones`는 EPSG:32652의 면이다."""
    easting = np.asarray(easting, dtype=np.int64)
    northing = np.asarray(northing, dtype=np.int64)
    try:
        with rasterio.Env(GDAL_CACHEMAX=_GDAL_CACHE_BYTES), rasterio.open(raster) as dataset:
            grid = read_grid(dataset)
            report("지정·보호구역 화소를 표시합니다.")
            zone = zone_mask(zones, grid)
            rows, cols = _center_pixels(grid, easting, northing)
            runs = ring_runs()
            pixels, cells = own_pixels(grid, easting, northing)
            empty = dataset.read(1) == aef.NODATA
            valid = ~empty

            ring_valid = window_sums(valid, rows, cols, runs)
            ring_zone = window_sums(valid & zone, rows, cols, runs)
            limit, whole = ZONE_SHARE_LIMIT
            unexcluded = ring_zone * whole > ring_valid * limit
            ring_used = np.where(unexcluded, ring_valid, ring_valid - ring_zone)
            own_count = np.bincount(
                cells, weights=valid.ravel()[pixels], minlength=easting.size
            ).astype(np.int64)
            _require_values(cell_ids, ring_used, own_count)

            ring = np.zeros((easting.size, aef.BAND_COUNT), dtype=np.float64)
            own = np.zeros_like(ring)
            report(f"격자 {easting.size:,}칸의 특징을 밴드 하나씩 계산합니다.")
            for index in range(aef.BAND_COUNT):
                band = dataset.read(index + 1)
                if not np.array_equal(band == aef.NODATA, empty):
                    raise EmbeddingError("밴드마다 자료 없음 화소가 다릅니다.")
                squares = signed_squares(band)
                own[:, index] = np.bincount(
                    cells, weights=squares.ravel()[pixels], minlength=easting.size
                )
                ring[:, index] = window_sums(np.where(zone, 0, squares), rows, cols, runs)
                if unexcluded.any():
                    ring[unexcluded, index] = window_sums(
                        squares, rows[unexcluded], cols[unexcluded], runs
                    )
                if (index + 1) % 16 == 0:
                    report(f"밴드 {index + 1}/{aef.BAND_COUNT}")
    except (rasterio.errors.RasterioError, OSError) as error:
        raise EmbeddingError(f"임베딩 파일을 읽을 수 없습니다: {raster} ({error})") from error
    stats = FeatureStats(
        cells=int(easting.size),
        zone_not_excluded_cells=int(unexcluded.sum()),
        ring_valid_min=int(ring_valid.min()),
        ring_valid_median=float(np.median(ring_valid)),
        zone_pixel_share=float(ring_zone.sum() / ring_valid.sum()),
    )
    return EmbeddingFeatures(_unit_rows(ring, ring_used), _unit_rows(own, own_count), stats)

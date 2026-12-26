"""옛 지도의 선 방향과 표고 자료의 경사 방향을 같은 꼴(두 배 각도의 복소수)로 만든다.

방향이 반대인 선도 같은 값이 되게 (gx + i·gy)²를 쓴다. 두 방향장은 줄인 화소(원본 4×4)의 격자에
만들며, 줄인 화소 (행, 열)의 중심은 원본 화소 (s·열 + (s−1)/2, s·행 + (s−1)/2)이다.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import rasterio
import rasterio.errors
from numpy.typing import NDArray
from rasterio.transform import Affine
from scipy import ndimage

from chigis.georef import corners
from chigis.georef.settings import GeorefSettings
from chigis.histmap.render import Gray
from chigis.histmap.sheets import Sheet

Field = NDArray[np.complex64]
FloatArray = NDArray[np.float64]

_STRIP_ROWS: Final = 1024
"""옛 지도를 이 줄 수씩 나누어 미분한다(원본 한 장이 9,400×7,200화소라 한꺼번에는 크다)."""
_GRID: Final = 16
"""표고를 읽을 자리는 이 줄인 화소 간격으로 좌표를 계산하고 사이는 선형으로 채운다."""


def _mean_blocks(values: NDArray[np.float32], scale: int) -> NDArray[np.float32]:
    rows, columns = values.shape[0] // scale, values.shape[1] // scale
    blocks = values[: rows * scale, : columns * scale].reshape(rows, scale, columns, scale)
    return np.asarray(blocks.mean(axis=(1, 3)), dtype=np.float32)


def _structure(gray: Gray, settings: GeorefSettings) -> list[NDArray[np.float32]]:
    """(gx² − gy², 2·gx·gy, gx² + gy²)를 줄인 것. 마지막은 |(gx + i·gy)²|이다."""
    scale = settings.scale
    height, width = gray.shape
    rows, columns = height // scale, width // scale
    sigma = settings.gradient_sigma_px
    # 가우스 창은 4σ에서 자른다. 조각마다 그보다 넓게 겹쳐야 이어 붙인 자리가 같다.
    margin = int(np.ceil(4 * sigma)) + 2
    step = _STRIP_ROWS - _STRIP_ROWS % scale
    parts = [np.empty((rows, columns), dtype=np.float32) for _ in range(3)]
    for top in range(0, rows * scale, step):
        bottom = min(top + step, rows * scale)
        low, high = max(top - margin, 0), min(bottom + margin, height)
        strip = gray[low:high].astype(np.float32)
        gx = ndimage.gaussian_filter(strip, sigma, order=(0, 1))
        gy = ndimage.gaussian_filter(strip, sigma, order=(1, 0))
        keep = (slice(top - low, bottom - low), slice(0, columns * scale))
        gx, gy = gx[keep], gy[keep]
        target = slice(top // scale, bottom // scale)
        parts[0][target] = _mean_blocks(gx * gx - gy * gy, scale)
        parts[1][target] = _mean_blocks(2 * gx * gy, scale)
        parts[2][target] = _mean_blocks(gx * gx + gy * gy, scale)
    return parts


def map_field(gray: Gray, settings: GeorefSettings) -> Field:
    """옛 지도의 방향장 `J / (|J| + |J|의 20% 분위수)`."""
    real, imaginary, magnitude = (
        ndimage.gaussian_filter(part, settings.field_sigma) for part in _structure(gray, settings)
    )
    floor = float(np.percentile(magnitude, settings.magnitude_percentile))
    denominator = magnitude + floor
    out = np.zeros(magnitude.shape, dtype=np.complex64)
    np.divide(real + 1j * imaginary, denominator, out=out, where=denominator > 0)
    return out


@dataclass(frozen=True, eq=False)
class DemSurface:
    """고른 표고의 3차 스플라인. 원본 좌표계는 EPSG:4326이다."""

    coefficients: NDArray[np.float64]
    transform: Affine

    def heights(self, rows: FloatArray, columns: FloatArray) -> FloatArray:
        """표고 화소 좌표(화소 중심이 정수)의 높이."""
        return np.asarray(
            ndimage.map_coordinates(
                self.coefficients,
                np.stack([rows, columns]),
                order=3,
                prefilter=False,
                mode="nearest",
            ),
            dtype=np.float64,
        )

    def pixel_of(self, lonlat: FloatArray) -> tuple[FloatArray, FloatArray]:
        """경위도 점의 표고 화소 (행, 열)."""
        columns = (lonlat[:, 0] - self.transform.c) / self.transform.a - 0.5
        rows = (lonlat[:, 1] - self.transform.f) / self.transform.e - 0.5
        return rows, columns


class DemError(Exception):
    """표고 자료가 기대와 다르다. 메시지는 사용자에게 보여 줄 한국어다."""


def _check_dem(source: Any, name: str) -> None:
    if source.crs is None or source.crs.to_epsg() != 4326:
        raise DemError(f"{name}의 좌표계는 EPSG:4326이어야 합니다.")
    if source.count != 1:
        raise DemError(f"{name}의 밴드는 1개여야 합니다.")
    transform = source.transform
    if transform.b or transform.d or transform.a <= 0 or transform.e >= 0:
        raise DemError(f"{name}은 북쪽이 위인 격자여야 합니다.")


def read_dem(path: Path, settings: GeorefSettings) -> DemSurface:
    """표고를 읽어 고른 뒤 3차 스플라인으로 만든다. 빈 값이 있으면 멈춘다."""
    try:
        with rasterio.open(path) as source:
            _check_dem(source, path.name)
            values = source.read(1).astype(np.float64)
            transform = source.transform
            nodata = source.nodata
    except rasterio.errors.RasterioError as error:
        raise DemError(f"{path.name}을 읽을 수 없습니다({type(error).__name__}).") from error
    if not np.isfinite(values).all() or (nodata is not None and (values == nodata).any()):
        raise DemError(f"{path.name}에 빈 값이 있습니다.")
    smoothed = ndimage.gaussian_filter(values, settings.dem_sigma)
    return DemSurface(ndimage.spline_filter(smoothed, order=3), transform)


def _sample_points(
    surface: DemSurface, sheet: Sheet, shape: tuple[int, int], settings: GeorefSettings
) -> tuple[FloatArray, FloatArray]:
    """줄인 화소 중심마다, 지금 방식으로 놓인 자리의 표고 화소 (행, 열)."""
    rows, columns = shape
    scale = settings.scale
    xs = np.arange(0, columns + _GRID, _GRID, dtype=np.float64)
    ys = np.arange(0, rows + _GRID, _GRID, dtype=np.float64)
    grid_x, grid_y = np.meshgrid(xs, ys)
    centers = np.column_stack(
        [grid_x.ravel() * scale + (scale - 1) / 2, grid_y.ravel() * scale + (scale - 1) / 2]
    )
    at = surface.pixel_of(corners.to_lonlat(sheet, centers))
    where_y, where_x = np.mgrid[0:rows, 0:columns]
    positions = np.stack([where_y / _GRID, where_x / _GRID])
    fine = [
        ndimage.map_coordinates(a.reshape(grid_x.shape), positions, order=1, mode="nearest")
        for a in at
    ]
    return fine[0], fine[1]


def dem_field(
    surface: DemSurface, sheet: Sheet, shape: tuple[int, int], settings: GeorefSettings
) -> Field:
    """표고의 경사 방향장 `K / (|K| + 1e-3) × clip(경사 / 0.12, 0, 1)`.

    `shape`는 옛 지도 방향장의 (행, 열)이다. 표고는 지금 방식으로 놓인 자리에서 읽는다.
    """
    heights = surface.heights(*_sample_points(surface, sheet, shape, settings))
    sigma = settings.dem_gradient_sigma
    zx = ndimage.gaussian_filter(heights, sigma, order=(0, 1))
    zy = ndimage.gaussian_filter(heights, sigma, order=(1, 0))
    slope = np.hypot(zx, zy) / settings.reduced_pixel_m
    real, imaginary, magnitude = (
        ndimage.gaussian_filter(part, settings.field_sigma)
        for part in (zx * zx - zy * zy, 2 * zx * zy, zx * zx + zy * zy)
    )
    weight = np.clip(slope / settings.full_slope, 0.0, 1.0)
    out = (real + 1j * imaginary) / (magnitude + 1e-3) * weight
    return np.asarray(out, dtype=np.complex64)

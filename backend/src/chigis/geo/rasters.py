"""입력 래스터를 분석 격자에 맞춘 EPSG:5179 래스터로 바꾸고, 격자 단위로 집계한다.

원본(EPSG:4326)이 덮지 못한 자리는 표고는 NaN, 토지피복은 0(nodata)으로 남긴다.
0이나 평균으로 채우지 않으므로, 모자란 범위는 뒤에서 격자별 검사로 드러난다.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import rasterio.errors
from numpy.typing import NDArray
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject

from chigis.geo.crs import ANALYSIS_CRS, EXCHANGE_CRS, EXCHANGE_EPSG
from chigis.geo.errors import InputDataError
from chigis.geo.features import (
    DEM_DATASET,
    DEM_PIXEL_M,
    ELEVATION_PLAUSIBLE_RANGE_M,
    FRACTION_CODES,
    LANDCOVER_DATASET,
    LANDCOVER_KNOWN_CODES,
    LANDCOVER_PIXEL_M,
)
from chigis.geo.grid import GridExtent

FloatArray = NDArray[np.float64]
CountArray = NDArray[np.int32]

# GDAL의 기본값(0.125화소)은 좌표 변환을 줄 단위로 근사해서, 같은 자료라도 원본 래스터의
# 범위나 처리 구간에 따라 위치가 수 m 달라진다. 0이면 화소마다 정확히 변환한다.
WARP_ERROR_TOLERANCE_PX = 0.0

DEM_LABEL = f"표고 자료({DEM_DATASET})"
LANDCOVER_LABEL = f"토지피복 자료({LANDCOVER_DATASET})"


def _open_source(path: Path, label: str) -> Any:
    try:
        return rasterio.open(path)
    except rasterio.errors.RasterioIOError as error:
        raise InputDataError(f"{label}을(를) 열 수 없습니다: {path} ({error})") from error


def _check_source(dataset: Any, path: Path, label: str) -> None:
    if dataset.crs is None:
        raise InputDataError(
            f"{label}에 좌표계 정보가 없습니다: {path}. "
            f"좌표계를 추측하지 않으므로 중단합니다. {EXCHANGE_CRS}이어야 합니다."
        )
    if dataset.crs.to_epsg() != EXCHANGE_EPSG:
        raise InputDataError(
            f"{label}의 좌표계가 기대와 다릅니다. 기대: {EXCHANGE_CRS}, "
            f"실제: {dataset.crs.to_string()} ({path}). 좌표계를 추측해 바꾸지 않으므로 중단합니다."
        )
    if dataset.count != 1:
        raise InputDataError(f"{label}의 밴드가 {dataset.count}개입니다. 1개여야 합니다: {path}")


def _transform(extent: GridExtent, pixel_size: int) -> Any:
    return from_origin(extent.easting_min, extent.northing_max, pixel_size, pixel_size)


def read_elevation(path: Path, extent: GridExtent) -> NDArray[np.float32]:
    """표고를 `extent`에 맞춘 EPSG:5179 25m 래스터로 양선형 변환한다.

    원본이 덮지 못한 자리는 NaN이다. nodata 표시가 없는 자료일 수 있으므로, 변환 결과에
    표고로 볼 수 없는 값이 있으면 멈춘다. 바다의 0m와 해안의 작은 음수는 정상 값이다.
    """
    shape = extent.pixel_shape(DEM_PIXEL_M)
    with _open_source(path, DEM_LABEL) as dataset:
        _check_source(dataset, path, DEM_LABEL)
        if not np.issubdtype(np.dtype(dataset.dtypes[0]), np.floating):
            raise InputDataError(
                f"{DEM_LABEL}의 값 형식이 {dataset.dtypes[0]}입니다. 실수형이어야 합니다: {path}"
            )
        elevation = np.full(shape, np.nan, dtype=np.float32)
        reproject(
            source=dataset.read(1),
            destination=elevation,
            src_transform=dataset.transform,
            src_crs=dataset.crs,
            src_nodata=dataset.nodata,
            dst_transform=_transform(extent, DEM_PIXEL_M),
            dst_crs=ANALYSIS_CRS,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
            tolerance=WARP_ERROR_TOLERANCE_PX,
        )
    low, high = ELEVATION_PLAUSIBLE_RANGE_M
    implausible = np.isinf(elevation) | (elevation < low) | (elevation > high)
    if implausible.any():
        values = elevation[implausible]
        raise InputDataError(
            f"{DEM_LABEL}에 표고로 볼 수 없는 값이 {int(implausible.sum())}화소 있습니다 "
            f"(허용 범위 {low:g}–{high:g}m, 발견된 값 {float(values.min()):g}~"
            f"{float(values.max()):g}). nodata 표시가 빠진 자료일 수 있어 중단합니다: {path}"
        )
    return elevation


def read_landcover(path: Path, extent: GridExtent) -> NDArray[np.uint8]:
    """토지피복 코드를 `extent`에 맞춘 EPSG:5179 10m 래스터로 최근접 변환한다.

    원본이 덮지 못한 자리와 원본의 nodata는 0이다. WorldCover에는 코드 0이 없다.
    """
    shape = extent.pixel_shape(LANDCOVER_PIXEL_M)
    with _open_source(path, LANDCOVER_LABEL) as dataset:
        _check_source(dataset, path, LANDCOVER_LABEL)
        if dataset.dtypes[0] != "uint8":
            raise InputDataError(
                f"{LANDCOVER_LABEL}의 값 형식이 {dataset.dtypes[0]}입니다. "
                f"uint8이어야 합니다: {path}"
            )
        codes = np.zeros(shape, dtype=np.uint8)
        reproject(
            source=dataset.read(1),
            destination=codes,
            src_transform=dataset.transform,
            src_crs=dataset.crs,
            src_nodata=0,
            dst_transform=_transform(extent, LANDCOVER_PIXEL_M),
            dst_crs=ANALYSIS_CRS,
            dst_nodata=0,
            resampling=Resampling.nearest,
            tolerance=WARP_ERROR_TOLERANCE_PX,
        )
    return codes


def block_mean(values: FloatArray, block: int) -> FloatArray:
    """block×block 화소 묶음마다의 평균. 묶음 안에 NaN이 하나라도 있으면 NaN이다."""
    rows, cols = values.shape
    if rows % block or cols % block:
        raise ValueError(f"배열 크기 {values.shape}가 {block}의 배수가 아닙니다.")
    blocks = values.reshape(rows // block, block, cols // block, block)
    return np.asarray(blocks.mean(axis=(1, 3)), dtype=np.float64)


def block_count(mask: NDArray[np.bool_], block: int) -> CountArray:
    """block×block 화소 묶음마다 True의 개수."""
    rows, cols = mask.shape
    if rows % block or cols % block:
        raise ValueError(f"배열 크기 {mask.shape}가 {block}의 배수가 아닙니다.")
    blocks = mask.reshape(rows // block, block, cols // block, block)
    return np.asarray(blocks.sum(axis=(1, 3), dtype=np.int32), dtype=np.int32)


def water_cells(water_pixels: CountArray, pixels_per_cell: int) -> NDArray[np.bool_]:
    """수면 화소가 절반 이상인 격자. 부동소수점 비율이 아니라 정수 개수로 비교한다."""
    return np.asarray(water_pixels * 2 >= pixels_per_cell, dtype=np.bool_)


@dataclass(frozen=True, eq=False)
class LandcoverCounts:
    """격자마다 화소 개수. 모든 배열의 모양은 (격자 행, 격자 열)이다."""

    pixels_per_cell: int
    by_fraction: dict[str, CountArray]
    no_data: CountArray
    unknown_code: CountArray


def landcover_counts(codes: NDArray[np.uint8], block: int) -> LandcoverCounts:
    """토지피복 코드를 격자 단위로 센다. 피처 열 이름별 화소 수와 값이 없는 화소 수를 담는다."""
    by_fraction = {name: block_count(codes == code, block) for name, code in FRACTION_CODES.items()}
    no_data = block_count(codes == 0, block)
    known = np.isin(codes, np.array(sorted(LANDCOVER_KNOWN_CODES), dtype=np.uint8))
    unknown_code = block_count(~known & (codes != 0), block)
    return LandcoverCounts(block * block, by_fraction, no_data, unknown_code)

"""WSF Evolution 시가지 자료(`dlr_wsf_evolution`)를 100m 격자마다 센다.

화소 값은 시가지로 처음 잡힌 해(1985–2015)이고 0은 자료가 없거나 시가지로 잡힌 적이 없다는
뜻이다. 토지피복과 같은 EPSG:5179 10m 화소로 최근접 변환한 뒤, 격자 100화소 가운데 그해까지
시가지가 된 화소를 센다. 위성영상으로 추정한 값이라 위험도 계산에는 쓰지 않는다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import rasterio
import rasterio.errors
from numpy.typing import NDArray
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject

from chigis.catalog.manifest import MANIFEST_FILENAME, ManifestError, changed_files, read_manifest
from chigis.catalog.store import raw_dir
from chigis.geo.crs import ANALYSIS_CRS, EXCHANGE_CRS, EXCHANGE_EPSG, analysis_to_lonlat_array
from chigis.geo.features import LANDCOVER_PIXEL_M
from chigis.geo.grid import GridExtent, GridSpec
from chigis.geo.rasters import WARP_ERROR_TOLERANCE_PX, block_count
from chigis.timeline.errors import TimelineError

SETTLEMENT_DATASET: Final = "dlr_wsf_evolution"
SETTLEMENT_OUTPUT: Final = "settlement.tif"
FIRST_YEAR: Final = 1985
LAST_YEAR: Final = 2015
_NOT_BUILT: Final = 0
FETCH_HINT: Final = (
    f"backend 폴더에서 `uv run chigis fetch --only {SETTLEMENT_DATASET}`를 실행하세요."
)

IntArray = NDArray[np.int64]
YearArray = NDArray[np.int16]


@dataclass(frozen=True)
class SettlementSource:
    path: Path
    sha256: str


def find_source(data_dir: Path) -> SettlementSource:
    """받아 둔 시가지 파일. 받은 기록이 없거나 파일이 기록과 다르면 멈춘다."""
    folder = raw_dir(data_dir, SETTLEMENT_DATASET)
    try:
        manifest = read_manifest(folder / MANIFEST_FILENAME)
    except ManifestError as error:
        raise TimelineError(
            f"시가지 자료의 받은 기록을 읽을 수 없습니다: {error} {FETCH_HINT}"
        ) from error
    if manifest is None:
        raise TimelineError(f"받은 시가지 자료가 없습니다. {FETCH_HINT}")
    digests = {entry.path: entry.sha256 for entry in manifest.files}
    if SETTLEMENT_OUTPUT not in digests or changed_files(manifest, folder):
        raise TimelineError(f"시가지 파일이 받은 기록과 다릅니다. {FETCH_HINT}")
    return SettlementSource(folder / SETTLEMENT_OUTPUT, digests[SETTLEMENT_OUTPUT])


def extent_of(easting: IntArray, northing: IntArray) -> GridExtent:
    """분석 격자를 모두 담는 가장 작은 100m 격자 범위."""
    spec = GridSpec()
    size = spec.cell_size
    return GridExtent.covering(
        spec,
        (
            float(easting.min()),
            float(northing.min()),
            float(easting.max() + size),
            float(northing.max() + size),
        ),
    )


def _outline(extent: GridExtent) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """범위의 둘레를 100m마다 찍은 경위도. 좌표 변환으로 변이 휘어도 빠뜨리지 않는다."""
    size = extent.spec.cell_size
    east = np.arange(extent.easting_min, extent.easting_max + size, size, dtype=np.float64)
    north = np.arange(extent.northing_min, extent.northing_max + size, size, dtype=np.float64)
    low_n = np.full(east.size, extent.northing_min, dtype=np.float64)
    high_n = np.full(east.size, extent.northing_max, dtype=np.float64)
    low_e = np.full(north.size, extent.easting_min, dtype=np.float64)
    high_e = np.full(north.size, extent.easting_max, dtype=np.float64)
    return analysis_to_lonlat_array(
        np.concatenate([east, east, low_e, high_e]),
        np.concatenate([low_n, high_n, north, north]),
    )


def _check_source(dataset: Any, path: Path, extent: GridExtent) -> None:
    if dataset.crs is None or dataset.crs.to_epsg() != EXCHANGE_EPSG:
        raise TimelineError(f"시가지 자료의 좌표계가 {EXCHANGE_CRS}이 아닙니다: {path}")
    if dataset.count != 1 or not np.issubdtype(np.dtype(dataset.dtypes[0]), np.integer):
        raise TimelineError(f"시가지 자료는 밴드 하나의 정수형이어야 합니다: {path}")
    west, south, east, north = dataset.bounds
    lon, lat = _outline(extent)
    if lon.min() < west or lon.max() > east or lat.min() < south or lat.max() > north:
        raise TimelineError(f"시가지 자료가 분석 범위를 다 덮지 않습니다: {path}. {FETCH_HINT}")


def read_years(path: Path, extent: GridExtent) -> YearArray:
    """`extent`의 10m 화소마다 시가지로 처음 잡힌 해(0은 없음). 원본 값이 다르면 멈춘다."""
    try:
        with rasterio.open(path) as dataset:
            _check_source(dataset, path, extent)
            values = dataset.read(1)
            transform, crs = dataset.transform, dataset.crs
    except rasterio.errors.RasterioIOError as error:
        raise TimelineError(f"시가지 자료를 열 수 없습니다: {path} ({error})") from error
    known = (values == _NOT_BUILT) | ((values >= FIRST_YEAR) & (values <= LAST_YEAR))
    if not known.all():
        raise TimelineError(
            f"시가지 자료에 0 또는 {FIRST_YEAR}–{LAST_YEAR}이 아닌 값이 "
            f"{int((~known).sum()):,}화소 있습니다: {path}"
        )
    years = np.zeros(extent.pixel_shape(LANDCOVER_PIXEL_M), dtype=np.int16)
    reproject(
        source=values.astype(np.int16),
        destination=years,
        src_transform=transform,
        src_crs=crs,
        src_nodata=_NOT_BUILT,
        dst_transform=from_origin(
            extent.easting_min, extent.northing_max, LANDCOVER_PIXEL_M, LANDCOVER_PIXEL_M
        ),
        dst_crs=ANALYSIS_CRS,
        dst_nodata=_NOT_BUILT,
        resampling=Resampling.nearest,
        tolerance=WARP_ERROR_TOLERANCE_PX,
    )
    return years


def built_pixels(
    years: YearArray,
    extent: GridExtent,
    easting: IntArray,
    northing: IntArray,
    until: Sequence[int],
) -> dict[int, IntArray]:
    """해마다, 격자(행 순서는 입력과 같다)마다 그해까지 시가지가 된 10m 화소의 수(0–100)."""
    rows, cols = extent.row_col(easting, northing)
    block = extent.pixels_per_cell(LANDCOVER_PIXEL_M)
    counts: dict[int, IntArray] = {}
    for year in until:
        mask = (years >= FIRST_YEAR) & (years <= year)
        counts[year] = block_count(mask, block)[rows, cols].astype(np.int64)
    return counts

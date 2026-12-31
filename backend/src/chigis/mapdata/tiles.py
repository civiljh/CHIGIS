"""격자 벡터 타일 `grid.pmtiles`(docs/API.md 2장)를 만들고, 빠진 격자가 없는지 확인한다.

- 점수는 저장한 float32 값을 그대로 버림한다. float32는 정수를 정확히 담으므로 반올림 보정 없이도
  61.0은 61이고, 84.99999…는 84다(`chigis.display`의 버림과 같다).
- GDAL은 타일이 크기·개수 제한을 넘으면 **경고 없이 격자를 버린다.** 그래서 만든 파일을 다시 읽어
  격자 번호(e, n)의 집합이 분석 격자와 같은지 확인한다.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Final

import geopandas as gpd
import numpy as np
import pyarrow as pa
import pyogrio
import pyogrio.errors
import shapely
from numpy.typing import NDArray

from chigis.geo.crs import EXCHANGE_CRS, analysis_to_lonlat_array
from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.risk.errors import OutputCheckError, RiskInputError
from chigis.risk.heritage_types import TYPE_ORDER
from chigis.risk.levels import CONFIDENCE, RISK, UNCERTAINTY, levels_of

LAYER: Final = "grid"
MIN_ZOOM: Final = 8
MAX_ZOOM: Final = 13
MAX_TILE_BYTES: Final = 20_000_000
MAX_TILE_FEATURES: Final = 400_000

# 타일 속성 → risk.parquet의 점수 열. 순서가 속성의 순서다.
SCORE_COLUMNS: Final = (
    ("risk", "risk_score"),
    ("confidence", "data_confidence"),
    ("uncertainty", "prediction_uncertainty"),
    ("environment", "environment_score"),
    *((kind.value, f"score_{kind.value}") for kind in TYPE_ORDER),
)
# (타일 속성, 등급 열, 경계). 환경 유사도는 위험도의 경계를 쓴다.
LEVEL_CHECKS: Final = (
    ("risk", "risk_level", RISK.bounds),
    ("confidence", "confidence_level", CONFIDENCE.bounds),
    ("uncertainty", "uncertainty_level", UNCERTAINTY.bounds),
    ("environment", "environment_level", RISK.bounds),
)

_PYOGRIO_ERRORS: Final = (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError)

IntArray = NDArray[np.int64]


def truncated_scores(values: NDArray[np.floating], column: str) -> NDArray[np.int32]:
    """0–100 점수를 소수점 아래를 버려 정수로 바꾼다. 저장 형식인 float32만 받는다."""
    if values.dtype != np.float32:
        raise RiskInputError(f"{column}은 float32여야 합니다. (실제: {values.dtype})")
    if not np.isfinite(values).all() or (values < 0).any() or (values > 100).any():
        raise OutputCheckError(f"{column}에 0–100을 벗어나거나 숫자가 아닌 값이 있습니다.")
    return np.floor(values).astype(np.int32)


def tile_scores(table: pa.Table) -> dict[str, NDArray[np.int32]]:
    """타일에 담을 정수 점수. 정수로 나눈 등급이 저장한 등급 열과 다르면 실패한다."""
    needed = [column for _, column in SCORE_COLUMNS] + [column for _, column, _ in LEVEL_CHECKS]
    missing = [column for column in needed if column not in table.column_names]
    if missing:
        raise RiskInputError(f"risk.parquet에 열이 없습니다: {', '.join(missing)}")
    scores = {
        name: truncated_scores(np.asarray(table.column(column).to_numpy()), column)
        for name, column in SCORE_COLUMNS
    }
    for name, level_column, bounds in LEVEL_CHECKS:
        stored = np.asarray(table.column(level_column).to_numpy())
        different = levels_of(scores[name].astype(np.float32), bounds) != stored
        if different.any():
            raise OutputCheckError(
                f"정수로 버린 점수의 등급이 {level_column}과 다른 격자가 "
                f"{int(different.sum()):,}개 있습니다."
            )
    return scores


def grid_frame(
    easting: IntArray, northing: IntArray, scores: Mapping[str, NDArray[np.int32]]
) -> gpd.GeoDataFrame:
    """격자 사각형(EPSG:4326)과 타일 속성. 행 순서는 입력과 같다."""
    size = DEFAULT_CELL_SIZE
    east = easting[:, None] + np.array([0, size, size, 0, 0])
    north = northing[:, None] + np.array([0, 0, size, size, 0])
    lon, lat = analysis_to_lonlat_array(
        east.ravel().astype(np.float64), north.ravel().astype(np.float64)
    )
    rings = shapely.linearrings(
        np.column_stack([lon, lat]), indices=np.repeat(np.arange(easting.size), 5)
    )
    data = {
        "e": (easting // size).astype(np.int32),
        "n": (northing // size).astype(np.int32),
        **scores,
    }
    return gpd.GeoDataFrame(data, geometry=shapely.polygons(rings), crs=EXCHANGE_CRS)


def write_grid_tiles(
    frame: gpd.GeoDataFrame,
    path: Path,
    *,
    layer: str = LAYER,
    min_zoom: int = MIN_ZOOM,
    max_zoom: int = MAX_ZOOM,
) -> None:
    """PMTiles를 쓴다. GDAL의 임시 파일은 `path`의 폴더에 생긴다."""
    try:
        pyogrio.write_dataframe(
            frame,
            path,
            driver="PMTiles",
            layer=layer,
            MINZOOM=min_zoom,
            MAXZOOM=max_zoom,
            MAX_SIZE=MAX_TILE_BYTES,
            MAX_FEATURES=MAX_TILE_FEATURES,
        )
    except _PYOGRIO_ERRORS as error:
        raise OutputCheckError(f"벡터 타일을 만들지 못했습니다: {error}") from error


def _cell_keys(east_index: IntArray, north_index: IntArray) -> IntArray:
    return np.unique(east_index.astype(np.int64) * 1_000_000 + north_index.astype(np.int64))


def _tile_keys(path: Path, zoom: int, layer: str) -> IntArray:
    try:
        frame = pyogrio.read_dataframe(
            path, layer=layer, columns=["e", "n"], read_geometry=False, ZOOM_LEVEL=zoom
        )
    except _PYOGRIO_ERRORS as error:
        raise OutputCheckError(f"벡터 타일(줌 {zoom})을 읽을 수 없습니다: {error}") from error
    return _cell_keys(frame["e"].to_numpy(), frame["n"].to_numpy())


def verify_grid_tiles(
    path: Path,
    easting: IntArray,
    northing: IntArray,
    *,
    layer: str = LAYER,
    min_zoom: int = MIN_ZOOM,
    max_zoom: int = MAX_ZOOM,
) -> None:
    """최소·최대 줌에서 다시 읽어 분석 격자가 하나도 빠지거나 더해지지 않았는지 확인한다."""
    expected = _cell_keys(easting // DEFAULT_CELL_SIZE, northing // DEFAULT_CELL_SIZE)
    for zoom in (min_zoom, max_zoom):
        found = _tile_keys(path, zoom, layer)
        if not np.array_equal(found, expected):
            raise OutputCheckError(
                f"벡터 타일(줌 {zoom})의 격자가 분석 격자와 다릅니다. 빠진 격자 "
                f"{np.setdiff1d(expected, found).size:,}개, 없는 격자 "
                f"{np.setdiff1d(found, expected).size:,}개. 타일 제한을 넘으면 GDAL이 격자를 "
                "버립니다."
            )

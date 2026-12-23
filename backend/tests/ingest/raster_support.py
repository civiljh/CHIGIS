"""래스터 수집 시험용 도우미. 작은 가짜 타일을 만든다. 실제 지형이 아니며 서버에 접속하지 않는다."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from numpy.typing import NDArray
from rasterio.transform import Affine

DEM_STEP = 1.0 / 3600.0
LANDCOVER_STEP = 1.0 / 12000.0

Values = Callable[[NDArray[np.int64], NDArray[np.int64]], Any]


def write_tile(
    path: Path,
    *,
    west: float,
    north: float,
    step: float,
    data: NDArray[Any],
    crs: str | None = "EPSG:4326",
    nodata: float | None = None,
    bands: int = 1,
) -> str:
    """왼쪽 위 모서리 (west, north)에서 시작하는 북향 타일."""
    path.parent.mkdir(parents=True, exist_ok=True)
    height, width = data.shape
    profile: dict[str, Any] = {
        "driver": "GTiff",
        "width": width,
        "height": height,
        "count": bands,
        "dtype": data.dtype.name,
        "transform": Affine(step, 0.0, west, 0.0, -step, north),
    }
    if crs is not None:
        profile["crs"] = crs
    if nodata is not None:
        profile["nodata"] = nodata
    with rasterio.open(path, "w", **profile) as dataset:
        for band in range(1, bands + 1):
            dataset.write(data, band)
    return str(path)


def quadrant_tiles(
    folder: Path,
    *,
    origin: tuple[float, float],
    step: float,
    cols: int,
    rows: int,
    split_col: int,
    split_row: int,
    values: Values,
    dtype: str,
    name: str = "tile",
) -> list[str]:
    """`origin`(왼쪽 위)부터 cols×rows인 가짜 격자를 네 장으로 나눈 타일.

    값은 전역 (행, 열) 번호로 정한다.
    """
    west, north = origin
    paths: list[str] = []
    for index, (row0, row1) in enumerate(((0, split_row), (split_row, rows))):
        for jndex, (col0, col1) in enumerate(((0, split_col), (split_col, cols))):
            grid_rows, grid_cols = np.meshgrid(
                np.arange(row0, row1, dtype=np.int64),
                np.arange(col0, col1, dtype=np.int64),
                indexing="ij",
            )
            data = np.asarray(values(grid_rows, grid_cols), dtype=dtype)
            paths.append(
                write_tile(
                    folder / f"{name}_{index}{jndex}.tif",
                    west=west + col0 * step,
                    north=north - row0 * step,
                    step=step,
                    data=data,
                )
            )
    return paths

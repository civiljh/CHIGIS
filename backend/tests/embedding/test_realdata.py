"""실제 자료: 격자 몇 칸의 둘레 값과 자기 값이 화소를 하나씩 더한 값과 같다.

유산을 평가하지 않는다. 받은 임베딩이나 `data/build`가 없으면 건너뛴다.
"""

import os
from pathlib import Path
from typing import Final

import numpy as np
import pyarrow.parquet as pq
import pytest
import rasterio
import shapely
from numpy.typing import NDArray
from rasterio.windows import Window
from shapely.geometry.base import BaseGeometry

from chigis.embedding.features import compute_features, load_zones
from chigis.ingest import aef

REPO_ROOT: Final = Path(__file__).resolve().parents[3]
DATA_DIR: Final = Path(os.environ.get("CHIGIS_DATA_DIR") or REPO_ROOT / "data")
RASTER: Final = DATA_DIR / "raw" / aef.AEF_ID / aef.OUTPUT_NAME
BUILD: Final = DATA_DIR / "build"
REACH: Final = 60  # 둘레 500m보다 넓게 읽는 화소 수

pytestmark = pytest.mark.realdata


def by_pixel(
    zones: list[BaseGeometry], easting: int, northing: int
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    x, y = aef.analysis_to_embedding(np.array([easting + 50.0]), np.array([northing + 50.0]))
    with rasterio.open(RASTER) as dataset:
        west, north = dataset.transform.c, dataset.transform.f
        col, row = int((x[0] - west) // 10), int((north - y[0]) // 10)
        data = dataset.read(window=Window(col - REACH, row - REACH, 2 * REACH + 1, 2 * REACH + 1))
    rows, cols = np.mgrid[row - REACH : row + REACH + 1, col - REACH : col + REACH + 1]
    boxes = shapely.box(
        west + cols * 10, north - (rows + 1) * 10, west + (cols + 1) * 10, north - rows * 10
    )
    nearby = [zone for zone in zones if zone.intersects(shapely.union_all(boxes[[0, -1]]).envelope)]
    zone = np.zeros(rows.shape, dtype=np.bool_)
    for polygon in nearby:
        zone |= shapely.intersects(boxes, polygon)
    squared = ((rows - row) ** 2 + (cols - col) ** 2) * 100
    valid = data[0] != aef.NODATA
    ring = (squared > 150**2) & (squared <= 500**2) & valid
    if (ring & zone).sum() * 10 <= ring.sum() * 9:
        ring &= ~zone
    center_x, center_y = aef.embedding_to_analysis(west + cols * 10 + 5.0, north - rows * 10 - 5.0)
    own = (
        valid
        & (center_x >= easting)
        & (center_x < easting + 100)
        & (center_y >= northing)
        & (center_y < northing + 100)
    )

    def unit(chosen: NDArray[np.bool_]) -> NDArray[np.float64]:
        values = data[:, chosen].astype(np.float64)
        mean = (np.sign(values) * (values / 127.5) ** 2).mean(axis=1)
        return np.asarray(mean / np.linalg.norm(mean))

    return unit(ring), unit(own)


def test_the_features_of_a_few_cells_match_pixel_by_pixel_sums() -> None:
    if not RASTER.is_file() or not (BUILD / "context.gpkg").is_file():
        pytest.skip(f"받은 임베딩이나 분석 결과가 없습니다: {DATA_DIR}")
    table = pq.read_table(BUILD / "features.parquet", columns=["cell_id", "easting", "northing"])
    cell_ids = table["cell_id"].to_pylist()
    easting = table["easting"].to_numpy().astype(np.int64)
    northing = table["northing"].to_numpy().astype(np.int64)
    zones = load_zones(BUILD / "context.gpkg")
    # 고르게 떨어진 네 칸과, 둘레에 지정·보호구역이 있는 한 칸
    chosen = [0, len(cell_ids) // 3, 2 * len(cell_ids) // 3, len(cell_ids) - 1]
    x, y = aef.analysis_to_embedding(easting + 50.0, northing + 50.0)
    centers = np.asarray(shapely.points(x, y), dtype=np.object_)
    tree = shapely.STRtree(centers)
    near = tree.query(zones[0], predicate="dwithin", distance=200.0)
    chosen.append(int(near[0]))

    result = compute_features(
        RASTER,
        zones,
        [cell_ids[i] for i in chosen],
        easting[chosen],
        northing[chosen],
    )

    for place, row in enumerate(chosen):
        ring, own = by_pixel(zones, int(easting[row]), int(northing[row]))
        np.testing.assert_allclose(result.ring[place], ring, rtol=0, atol=1e-12)
        np.testing.assert_allclose(result.own[place], own, rtol=0, atol=1e-12)

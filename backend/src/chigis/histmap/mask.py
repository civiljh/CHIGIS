"""지도를 그릴 범위: 시 경계 안에서 바다를 뺀 면.

바다는 분석에서 뺀 수면 격자 가운데 서로 닿은(대각선 포함) 가장 큰 덩어리다. 해안선이 잘리지 않게
바다가 아닌 격자에서 150m 안까지는 남긴다. 경계선에서 바다로 뻗은 쪽에도 좁은 띠가 남지 않는다.
저수지 같은 작은 수면은 바다가 아니므로 지우지 않는다.
"""

from typing import Final

import numpy as np
import shapely
from numpy.typing import NDArray
from scipy import ndimage
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import analysis_to_lonlat_array
from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.histmap.georef import lonlat_to_mercator

COAST_M: Final = 150.0
# 긴 변은 잘게 나눠 좌표계를 바꾼다(EPSG:5179의 직선이 화면 좌표에서 휘지 않게).
_SEGMENT_M: Final = 100.0

IntArray = NDArray[np.int64]


def sea_cells(easting: IntArray, northing: IntArray) -> NDArray[np.bool_]:
    """제외 격자(왼쪽 아래 좌표) 가운데 바다(가장 큰 덩어리)인 것."""
    if easting.size == 0:
        return np.zeros(0, dtype=bool)
    columns = (easting // DEFAULT_CELL_SIZE) - (easting.min() // DEFAULT_CELL_SIZE)
    rows = (northing // DEFAULT_CELL_SIZE) - (northing.min() // DEFAULT_CELL_SIZE)
    grid = np.zeros((int(rows.max()) + 1, int(columns.max()) + 1), dtype=bool)
    grid[rows, columns] = True
    labels, _ = ndimage.label(grid, structure=ndimage.generate_binary_structure(2, 2))
    largest = int(np.argmax(np.bincount(labels.ravel())[1:])) + 1
    return np.asarray(labels[rows, columns] == largest, dtype=bool)


def _cell_boxes(easting: IntArray, northing: IntArray) -> NDArray[np.object_]:
    size = DEFAULT_CELL_SIZE
    return np.asarray(shapely.box(easting, northing, easting + size, northing + size))


def visible_region(
    city: BaseGeometry,
    land_easting: IntArray,
    land_northing: IntArray,
    excluded_easting: IntArray,
    excluded_northing: IntArray,
) -> BaseGeometry:
    """지도를 그릴 면(EPSG:5179). `land_*`는 분석 격자, `excluded_*`는 수면이라 뺀 격자다."""
    sea = sea_cells(excluded_easting, excluded_northing)
    not_sea = np.concatenate(
        [
            _cell_boxes(land_easting, land_northing),
            _cell_boxes(excluded_easting[~sea], excluded_northing[~sea]),
        ]
    )
    return shapely.intersection(city, shapely.union_all(not_sea).buffer(COAST_M))


def to_mercator(geometry: BaseGeometry) -> BaseGeometry:
    """EPSG:5179 도형을 화면 좌표(EPSG:3857)로 바꾼다."""

    def convert(coords: NDArray[np.float64]) -> NDArray[np.float64]:
        lon, lat = analysis_to_lonlat_array(coords[:, 0], coords[:, 1])
        x, y = lonlat_to_mercator(lon, lat)
        return np.column_stack([x, y])

    return shapely.transform(shapely.segmentize(geometry, _SEGMENT_M), convert)

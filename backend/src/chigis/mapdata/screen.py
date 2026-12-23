"""EPSG:5179 도형을 지도 화면용 경도·위도 도형으로 바꾼다.

- 면과 선은 호출하는 쪽이 정한 거리로 단순화한다. 단순화 때문에 도형이 사라지거나 잘못되면
  원본을 쓴다. 위상을 보존하는 단순화는 작은 면을 지우지 않고 삼각형으로 납작하게 만들므로,
  조각 하나라도 면적이 `MAX_AREA_CHANGE`보다 많이 달라지면 사라진 것으로 본다.
- 좌표는 경도·위도 소수 6자리(약 10cm)다. 반올림으로 면이 잘못되면 같은 격자에 맞춰
  고친다(`set_precision`).
"""

from typing import Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import analysis_to_lonlat_array
from chigis.risk.errors import OutputCheckError

COORDINATE_DECIMALS: Final = 6
MAX_AREA_CHANGE: Final = 0.10

_GRID_SIZE: Final = 10.0**-COORDINATE_DECIMALS
_POLYGON_TYPES: Final = ("Polygon", "MultiPolygon")


def _lonlat(geometry: BaseGeometry) -> BaseGeometry:
    def convert(coords: NDArray[np.float64]) -> NDArray[np.float64]:
        lon, lat = analysis_to_lonlat_array(coords[:, 0], coords[:, 1])
        return np.column_stack([lon, lat])

    return shapely.transform(geometry, convert)


def _rounded(geometry: BaseGeometry) -> BaseGeometry:
    def convert(coords: NDArray[np.float64]) -> NDArray[np.float64]:
        return np.round(coords, COORDINATE_DECIMALS)

    return shapely.transform(geometry, convert)


def _is_polygon(geometry: BaseGeometry) -> bool:
    return (
        geometry.geom_type in _POLYGON_TYPES
        and not geometry.is_empty
        and geometry.is_valid
        and geometry.area > 0
    )


def _oriented(geometry: BaseGeometry) -> BaseGeometry:
    """GeoJSON(RFC 7946)의 방향: 바깥 고리는 반시계, 구멍은 시계."""
    return shapely.orient_polygons(geometry, exterior_cw=False)


def _keeps_shape(original: BaseGeometry, simplified: BaseGeometry) -> bool:
    """단순화해도 조각의 수가 같고 조각마다 면적이 크게 달라지지 않았는가."""
    if not _is_polygon(simplified):
        return False
    before = shapely.get_parts(original)
    after = shapely.get_parts(simplified)
    if len(before) != len(after):
        return False
    change = np.abs(shapely.area(after) / shapely.area(before) - 1.0)
    return bool((change <= MAX_AREA_CHANGE).all())


def to_screen(geometry: BaseGeometry) -> BaseGeometry:
    """단순화하지 않고 경도·위도 6자리로 바꾼다. 면은 유효해야 하므로 필요하면 고친다."""
    converted = _lonlat(geometry)
    rounded = _rounded(converted)
    if geometry.geom_type not in _POLYGON_TYPES:
        return rounded
    if not _is_polygon(rounded):
        rounded = _rounded(shapely.set_precision(converted, _GRID_SIZE))
    if not _is_polygon(rounded):
        raise OutputCheckError("면 도형을 경도·위도 소수 6자리로 나타낼 수 없습니다.")
    return _oriented(rounded)


def screen_polygon(original: BaseGeometry, tolerance_m: float) -> BaseGeometry:
    """면을 `tolerance_m`로 단순화해 바꾼다. 사라지거나 잘못되면 원본을 바꾼다."""
    simplified = shapely.simplify(original, tolerance_m, preserve_topology=True)
    if _keeps_shape(original, simplified):
        rounded = _rounded(_lonlat(simplified))
        if _is_polygon(rounded):
            return _oriented(rounded)
    return to_screen(original)


def screen_line(original: BaseGeometry, tolerance_m: float) -> BaseGeometry:
    """선을 `tolerance_m`로 단순화해 바꾼다. 길이가 없어지면 원본을 바꾼다."""
    simplified = shapely.simplify(original, tolerance_m, preserve_topology=True)
    if simplified.is_empty or simplified.length == 0:
        simplified = original
    return to_screen(simplified)

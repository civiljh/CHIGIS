"""좌표계 변환. 좌표를 바꾸는 코드는 이 모듈에만 둔다 (ADR-0002).

- 분석 좌표계: EPSG:5179 (미터, easting·northing 순서)
- 교환 좌표계: EPSG:4326 (경도·위도 순서)

경도·위도가 지금 도시의 주변 범위(프로필의 `checks.wide`)를 벗어나면 오류로 처리한다. 경도와
위도를 바꿔 넣은 경우도 같은 검사에서 걸러진다. 좌표계를 추측하는 코드는 두지 않는다.
"""

from functools import lru_cache
from typing import Final

import numpy as np
from numpy.typing import NDArray
from pyproj import Transformer

from chigis import region
from chigis.geo.errors import CoordinateError

ANALYSIS_EPSG: Final = 5179
EXCHANGE_EPSG: Final = 4326
ANALYSIS_CRS: Final = f"EPSG:{ANALYSIS_EPSG}"
EXCHANGE_CRS: Final = f"EPSG:{EXCHANGE_EPSG}"

# 경주시와 그 주변을 넉넉히 포함하는 범위(도). 양 끝값을 포함한다. 다른 모듈(address, georef,
# zone)이 가져다 쓰며 기본 도시(경주시) 프로필의 `checks.wide`와 같다. 이 모듈의 검사는 지금
# 도시의 프로필을 읽는다.
LON_RANGE: Final = (128.0, 131.0)
LAT_RANGE: Final = (34.0, 37.0)

FloatArray = NDArray[np.float64]


@lru_cache(maxsize=1)
def _to_analysis() -> Transformer:
    return Transformer.from_crs(EXCHANGE_CRS, ANALYSIS_CRS, always_xy=True)


@lru_cache(maxsize=1)
def _to_exchange() -> Transformer:
    return Transformer.from_crs(ANALYSIS_CRS, EXCHANGE_CRS, always_xy=True)


def _in_range(values: FloatArray, bounds: tuple[float, float]) -> NDArray[np.bool_]:
    return (values >= bounds[0]) & (values <= bounds[1])


def check_lonlat(lon: FloatArray, lat: FloatArray) -> None:
    """경도·위도가 지금 도시의 주변 범위 안인지 확인한다. 벗어나면 CoordinateError."""
    if not (np.isfinite(lon).all() and np.isfinite(lat).all()):
        raise CoordinateError("경도·위도에 숫자가 아니거나 무한대인 값이 있습니다.")
    wide = region.current().checks.wide
    lon_ok = _in_range(lon, wide.lon)
    lat_ok = _in_range(lat, wide.lat)
    if lon_ok.all() and lat_ok.all():
        return
    index = int(np.argmin(lon_ok & lat_ok))
    bad_lon, bad_lat = float(lon.flat[index]), float(lat.flat[index])
    message = (
        f"좌표 (경도 {bad_lon}, 위도 {bad_lat})가 허용 범위 "
        f"(경도 {wide.lon[0]:g}–{wide.lon[1]:g}, 위도 {wide.lat[0]:g}–{wide.lat[1]:g})를 "
        "벗어났습니다."
    )
    swapped = wide.lon[0] <= bad_lat <= wide.lon[1] and wide.lat[0] <= bad_lon <= wide.lat[1]
    if swapped:
        message += " 경도와 위도의 순서가 바뀐 것으로 보입니다. (경도, 위도) 순서로 입력하세요."
    raise CoordinateError(message)


def lonlat_to_analysis_array(lon: FloatArray, lat: FloatArray) -> tuple[FloatArray, FloatArray]:
    """EPSG:4326 (경도, 위도) 배열을 EPSG:5179 (easting, northing)으로 바꾼다."""
    check_lonlat(lon, lat)
    easting, northing = _to_analysis().transform(lon, lat)
    return np.asarray(easting, dtype=np.float64), np.asarray(northing, dtype=np.float64)


def analysis_to_lonlat_array(
    easting: FloatArray, northing: FloatArray
) -> tuple[FloatArray, FloatArray]:
    """EPSG:5179 (easting, northing) 배열을 EPSG:4326 (경도, 위도)로 바꾼다.

    결과가 도시 주변 범위를 벗어나면 입력이 잘못된 것이므로 오류로 처리한다.
    easting과 northing을 바꿔 넣은 경우도 여기서 걸러진다.
    """
    if not (np.isfinite(easting).all() and np.isfinite(northing).all()):
        raise CoordinateError("easting·northing에 숫자가 아니거나 무한대인 값이 있습니다.")
    lon, lat = _to_exchange().transform(easting, northing)
    lon_array = np.asarray(lon, dtype=np.float64)
    lat_array = np.asarray(lat, dtype=np.float64)
    try:
        check_lonlat(lon_array, lat_array)
    except CoordinateError as error:
        city = region.current().names.short_ko
        raise CoordinateError(
            f"EPSG:5179 좌표를 경도·위도로 바꾼 결과가 {city} 주변 범위를 벗어났습니다. "
            f"easting·northing 값이나 순서를 확인하세요. ({error})"
        ) from error
    return lon_array, lat_array


def lonlat_to_analysis(lon: float, lat: float) -> tuple[float, float]:
    easting, northing = lonlat_to_analysis_array(
        np.array([lon], dtype=np.float64), np.array([lat], dtype=np.float64)
    )
    return float(easting[0]), float(northing[0])


def analysis_to_lonlat(easting: float, northing: float) -> tuple[float, float]:
    lon, lat = analysis_to_lonlat_array(
        np.array([easting], dtype=np.float64), np.array([northing], dtype=np.float64)
    )
    return float(lon[0]), float(lat[0])

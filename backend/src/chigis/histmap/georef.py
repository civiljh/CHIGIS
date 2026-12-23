"""도쿄 측지계 ↔ WGS84, 도엽 안의 위치(쌍선형 보간), 웹 메르카토르 좌표.

EPSG:4326 ↔ 5179 변환은 `chigis.geo.crs`를 쓴다. 도쿄 측지계 변환과 화면(EPSG:3857) 좌표는 이
지도에서만 필요해 여기에 둔다(ADR-0002의 '좌표 변환은 한 모듈에서' 규칙의 예외).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

import numpy as np
from numpy.typing import NDArray
from pyproj import Transformer

from chigis.histmap.sheets import Sheet

FloatArray = NDArray[np.float64]

# "Tokyo to WGS 84 (5)": 베셀 타원체에서 (-147, 506, 687)m 평행 이동, 정확도 4m. pyproj가 고르는
# 기본 변환은 설치된 버전에 따라 다르므로 파이프라인을 직접 적는다.
TOKYO_TO_WGS84: Final = (
    "+proj=pipeline "
    "+step +proj=unitconvert +xy_in=deg +xy_out=rad "
    "+step +proj=cart +ellps=bessel "
    "+step +proj=helmert +x=-147 +y=506 +z=687 "
    "+step +inv +proj=cart +ellps=WGS84 "
    "+step +proj=unitconvert +xy_in=rad +xy_out=deg"
)
MERCATOR_RADIUS: Final = 6378137.0
"""EPSG:3857이 쓰는 구의 반지름(m)."""
MERCATOR_HALF: Final = math.pi * MERCATOR_RADIUS
NOT_DRAWN: Final = -1
_NEWTON_STEPS: Final = 20
EDGE_RAMP_PX: Final = 100.0
"""도곽선에서 이 거리 안은 읽는 자리를 안쪽으로 조금씩 당긴다(도곽선에서 여백 값만큼, 여기서 0).
선·여백을 읽지 않으면서 원본의 한 줄이 띠 전체에 되풀이되지 않게 한다."""


@lru_cache(maxsize=1)
def _datum() -> Transformer:
    return Transformer.from_pipeline(TOKYO_TO_WGS84)


def tokyo_to_wgs84(lon: FloatArray, lat: FloatArray) -> tuple[FloatArray, FloatArray]:
    wgs_lon, wgs_lat = _datum().transform(lon, lat)
    return np.asarray(wgs_lon, dtype=np.float64), np.asarray(wgs_lat, dtype=np.float64)


def wgs84_to_tokyo(lon: FloatArray, lat: FloatArray) -> tuple[FloatArray, FloatArray]:
    tokyo_lon, tokyo_lat = _datum().transform(lon, lat, direction="INVERSE")
    return np.asarray(tokyo_lon, dtype=np.float64), np.asarray(tokyo_lat, dtype=np.float64)


def lonlat_to_mercator(lon: FloatArray, lat: FloatArray) -> tuple[FloatArray, FloatArray]:
    x = MERCATOR_RADIUS * np.radians(lon)
    y = MERCATOR_RADIUS * np.arcsinh(np.tan(np.radians(lat)))
    return x, y


def mercator_to_lonlat(x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray]:
    lon = np.degrees(x / MERCATOR_RADIUS)
    lat = np.degrees(np.arctan(np.sinh(y / MERCATOR_RADIUS)))
    return lon, lat


# --- 도엽 안의 위치 ------------------------------------------------------------------------------


def uv_to_pixel(sheet: Sheet, u: FloatArray, v: FloatArray) -> tuple[FloatArray, FloatArray]:
    """도곽 안의 비율 (u: 서→동, v: 북→남)을 네 모서리로 쌍선형 보간한 화소로 바꾼다."""
    weights = ((1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v)
    corners = (sheet.top_left, sheet.top_right, sheet.bottom_left, sheet.bottom_right)
    x = sum(weight * corner[0] for weight, corner in zip(weights, corners, strict=True))
    y = sum(weight * corner[1] for weight, corner in zip(weights, corners, strict=True))
    return np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)


def pixel_to_uv(sheet: Sheet, x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray]:
    """`uv_to_pixel`의 반대(뉴턴법). 도곽 밖의 화소도 같은 식을 이어서 푼다."""
    u = np.full_like(x, 0.5, dtype=np.float64)
    v = np.full_like(y, 0.5, dtype=np.float64)
    tl, tr, bl, br = (
        sheet.top_left,
        sheet.top_right,
        sheet.bottom_left,
        sheet.bottom_right,
    )
    for _ in range(_NEWTON_STEPS):
        px, py = uv_to_pixel(sheet, u, v)
        dx_du = (tr[0] - tl[0]) * (1 - v) + (br[0] - bl[0]) * v
        dy_du = (tr[1] - tl[1]) * (1 - v) + (br[1] - bl[1]) * v
        dx_dv = (bl[0] - tl[0]) * (1 - u) + (br[0] - tr[0]) * u
        dy_dv = (bl[1] - tl[1]) * (1 - u) + (br[1] - tr[1]) * u
        determinant = dx_du * dy_dv - dx_dv * dy_du
        error_x, error_y = x - px, y - py
        u = u + (error_x * dy_dv - dx_dv * error_y) / determinant
        v = v + (dx_du * error_y - error_x * dy_du) / determinant
    return u, v


def pixel_to_tokyo(sheet: Sheet, x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray]:
    u, v = pixel_to_uv(sheet, x, y)
    lon = sheet.west + u * (sheet.east - sheet.west)
    lat = sheet.north - v * (sheet.north - sheet.south)
    return lon, lat


def _sizes(sheet: Sheet) -> tuple[float, float]:
    """도곽의 평균 너비와 높이(화소). 안쪽으로 들어가는 거리를 비율로 바꿀 때 쓴다."""
    width = (
        math.dist(sheet.top_left, sheet.top_right)
        + math.dist(sheet.bottom_left, sheet.bottom_right)
    ) / 2
    height = (
        math.dist(sheet.top_left, sheet.bottom_left)
        + math.dist(sheet.top_right, sheet.bottom_right)
    ) / 2
    return width, height


def _extension_limit(sheet: Sheet, v: FloatArray, y: FloatArray) -> FloatArray:
    """도곽선 동쪽 밖에서 이어 쓸 수 있는 x의 최댓값. 연장하지 않는 줄은 도곽선의 x다."""
    neatline = sheet.top_right[0] * (1 - v) + sheet.bottom_right[0] * v
    extension = sheet.extension
    if extension is None:
        return neatline
    limit = neatline.copy()
    previous = -math.inf
    for until, x_max in extension.steps:
        rows = (y >= previous) & (y < until)
        limit[rows] = np.minimum(neatline[rows] + extension.max_px, x_max)
        previous = until
    return limit


def _pulled(
    t: FloatArray,
    size: float,
    low: float,
    high: float,
    *,
    open_high: NDArray[np.bool_] | None = None,
) -> FloatArray:
    """도곽 비율 t(0–1)의 두 끝을 `low`·`high` 화소만큼 안으로 당긴다. `open_high`인 점은 큰 쪽
    끝이 없다(도곽선 밖으로 이어지는 줄)."""
    near_low = np.clip(1 - t * size / EDGE_RAMP_PX, 0, 1)
    near_high = np.clip(1 - (1 - t) * size / EDGE_RAMP_PX, 0, 1)
    if open_high is not None:
        near_high = np.where(open_high, 0.0, near_high)
    return np.asarray(t + (low * near_low - high * near_high) / size, dtype=np.float64)


@dataclass(frozen=True)
class Located:
    """점마다 어느 도엽의 어느 화소를 읽는지."""

    sheet: NDArray[np.int8]
    """도엽의 번호(주어진 순서). 그리지 않는 점은 `NOT_DRAWN`."""
    x: FloatArray
    y: FloatArray


def locate(sheets: Sequence[Sheet], lon: FloatArray, lat: FloatArray) -> Located:
    """도쿄 측지계 경위도의 점을 도곽선으로 정해진 한 도엽에만 맡긴다(겹쳐 섞지 않는다).

    경계선 위의 점은 서·남쪽 선을 포함하고 동·북쪽 선을 뺀 도엽이 갖는다. 돌려주는 화소는 도곽선
    가까이에서 안쪽으로 당긴 것이다(`EDGE_RAMP_PX`). 동쪽 연장이 있는 도엽은 연장 범위의 점도
    갖는다.
    """
    index = np.full(lon.shape, NOT_DRAWN, dtype=np.int8)
    x = np.zeros(lon.shape, dtype=np.float64)
    y = np.zeros(lon.shape, dtype=np.float64)
    for number, sheet in enumerate(sheets):
        in_rows = (lat >= sheet.south) & (lat < sheet.north) & (index == NOT_DRAWN)
        in_frame = in_rows & (lon >= sheet.west) & (lon < sheet.east)
        u = (lon - sheet.west) / (sheet.east - sheet.west)
        v = (sheet.north - lat) / (sheet.north - sheet.south)
        width, height = _sizes(sheet)
        extended = np.zeros(lon.shape, dtype=bool)
        open_east = np.zeros(lon.shape, dtype=bool)
        if sheet.extension is not None:
            beyond = in_rows & (lon >= sheet.east)
            edge_x, edge_y = uv_to_pixel(sheet, np.ones_like(u), v)
            open_east = _extension_limit(sheet, v, edge_y) > edge_x
            candidate_x, candidate_y = uv_to_pixel(sheet, u, v)
            extended = beyond & (candidate_x <= _extension_limit(sheet, v, candidate_y))
        inside = in_frame | extended
        if not inside.any():
            continue
        inset = sheet.inset
        # 지도가 도곽선 밖으로 이어지는 줄에는 동쪽 도곽선이 없으므로 동쪽은 당기지 않는다.
        inner_u = _pulled(u[inside], width, inset.left, inset.right, open_high=open_east[inside])
        inner_v = _pulled(v[inside], height, inset.top, inset.bottom)
        x[inside], y[inside] = uv_to_pixel(sheet, inner_u, inner_v)
        index[inside] = number
    return Located(index, x, y)

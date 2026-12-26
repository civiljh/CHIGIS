"""지금 방식(P1): 도엽 네 모서리에 인쇄된 경위도로 화소를 땅에 놓는 것과 그 반대.

화소 → 도쿄 측지계 → WGS84 → EPSG:5179. 화소 좌표는 정수가 화소의 중심이다.
"""

from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.geo.crs import lonlat_to_analysis_array
from chigis.histmap.georef import (
    pixel_to_tokyo,
    pixel_to_uv,
    tokyo_to_wgs84,
    uv_to_pixel,
    wgs84_to_tokyo,
)
from chigis.histmap.sheets import Sheet

FloatArray = NDArray[np.float64]
"""모양이 (N, 2)인 좌표 배열은 화소 (x, y), 경위도 (lon, lat), EPSG:5179 (easting, northing)."""

_FRAME_TOLERANCE: Final = 1e-4
"""도곽 비율의 허용 오차(1만분의 1은 약 1화소). 경위도를 반올림해 보낸 점도 안쪽으로 본다."""


def to_lonlat(sheet: Sheet, pixels: FloatArray) -> FloatArray:
    """지금 방식으로 화소가 놓이는 WGS84 경위도."""
    lon, lat = tokyo_to_wgs84(*pixel_to_tokyo(sheet, pixels[:, 0], pixels[:, 1]))
    return np.column_stack([lon, lat])


def ground_of_lonlat(lonlat: FloatArray) -> FloatArray:
    return np.column_stack(lonlat_to_analysis_array(lonlat[:, 0], lonlat[:, 1]))


def to_ground(sheet: Sheet, pixels: FloatArray) -> FloatArray:
    """지금 방식으로 화소가 놓이는 EPSG:5179 좌표."""
    return ground_of_lonlat(to_lonlat(sheet, pixels))


def frame_fraction(sheet: Sheet, lonlat: FloatArray) -> tuple[FloatArray, FloatArray]:
    """WGS84 점이 도곽의 어디인지 (u: 서→동, v: 북→남). 0–1 밖이면 도곽 밖이다."""
    lon, lat = wgs84_to_tokyo(lonlat[:, 0], lonlat[:, 1])
    u = (lon - sheet.west) / (sheet.east - sheet.west)
    v = (sheet.north - lat) / (sheet.north - sheet.south)
    return u, v


def to_pixels(sheet: Sheet, lonlat: FloatArray) -> FloatArray:
    """`to_lonlat`의 반대."""
    u, v = frame_fraction(sheet, lonlat)
    return np.column_stack(uv_to_pixel(sheet, u, v))


def row_limit(sheet: Sheet, y: FloatArray) -> FloatArray:
    """각 줄에서 지도를 읽을 수 있는 x의 최댓값: 동쪽 도곽선, 연장이 있는 줄은 연장 끝."""
    top, bottom = sheet.top_right, sheet.bottom_right
    share = np.clip((y - top[1]) / (bottom[1] - top[1]), 0.0, 1.0)
    neatline = top[0] + (bottom[0] - top[0]) * share
    if sheet.extension is None:
        return np.asarray(neatline, dtype=np.float64)
    limit = np.array(neatline, dtype=np.float64)
    previous = -np.inf
    for until, x_max in sheet.extension.steps:
        rows = (y >= previous) & (y < until)
        limit[rows] = np.minimum(neatline[rows] + sheet.extension.max_px, x_max)
        previous = until
    return limit


def within(
    sheet: Sheet, u: FloatArray, v: FloatArray, x: FloatArray, y: FloatArray
) -> NDArray[np.bool_]:
    """도곽 비율 (u, v)이고 화소 (x, y)인 점이 도곽 안(동쪽 연장이 있으면 연장 범위 포함)인지."""
    low, high = -_FRAME_TOLERANCE, 1 + _FRAME_TOLERANCE
    rows = (v >= low) & (v <= high)
    inside = rows & (u >= low) & (u <= high)
    if sheet.extension is None:
        return np.asarray(inside, dtype=bool)
    return np.asarray(inside | (rows & (u > high) & (x <= row_limit(sheet, y))), dtype=bool)


def frame_fraction_of_pixels(sheet: Sheet, pixels: FloatArray) -> FloatArray:
    """화소 (N, 2)의 도곽 비율 (N, 2): (u, v)."""
    return np.column_stack(pixel_to_uv(sheet, pixels[:, 0], pixels[:, 1]))


def inside_sheet(sheet: Sheet, pixels: FloatArray) -> NDArray[np.bool_]:
    """화소가 도곽 안(연장 범위 포함)인지."""
    x, y = pixels[:, 0], pixels[:, 1]
    return within(sheet, *pixel_to_uv(sheet, x, y), x, y)


def affine_of(sheet: Sheet) -> FloatArray:
    """지금 방식을 가장 가까이 따르는 아핀 식의 선형 부분(화소 → m, 2×2)."""
    pixels = np.array(
        [sheet.top_left, sheet.top_right, sheet.bottom_left, sheet.bottom_right], dtype=np.float64
    )
    design = np.column_stack([pixels - pixels.mean(axis=0), np.ones(len(pixels))])
    ground = to_ground(sheet, pixels)
    coefficients = np.linalg.lstsq(design, ground, rcond=None)[0]
    return np.asarray(coefficients[:2].T, dtype=np.float64)

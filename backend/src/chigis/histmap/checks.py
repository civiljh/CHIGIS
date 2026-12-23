"""위치 확인(옛 지도의 삼각점·표고점 ↔ 표고 자료의 같은 봉우리)과 덮는 비율."""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from chigis.geo.crs import lonlat_to_analysis_array
from chigis.histmap.georef import NOT_DRAWN, locate, pixel_to_tokyo, tokyo_to_wgs84, wgs84_to_tokyo
from chigis.histmap.result import PositionCheck
from chigis.histmap.sheets import Atlas, Sheet

TOLERANCE_M = 1.0

FloatArray = NDArray[np.float64]


class PositionMismatchError(Exception):
    """확인 지점의 차이가 모서리 값을 정할 때 잰 값과 다르다."""


def checkpoint_offsets(atlas: Atlas) -> tuple[FloatArray, FloatArray]:
    """지점마다 (지도에서 계산한 위치 − 표고 자료의 위치)의 동쪽·북쪽 성분(m)."""
    by_id = {sheet.sheet_id: sheet for sheet in atlas.sheets}
    east: list[float] = []
    north: list[float] = []
    for point in atlas.checkpoints:
        sheet = by_id[point.sheet_id]
        x = np.array([point.pixel[0]], dtype=np.float64)
        y = np.array([point.pixel[1]], dtype=np.float64)
        easting, northing = lonlat_to_analysis_array(*tokyo_to_wgs84(*pixel_to_tokyo(sheet, x, y)))
        east.append(float(easting[0]) - point.target[0])
        north.append(float(northing[0]) - point.target[1])
    return np.array(east), np.array(north)


def position_check(atlas: Atlas) -> PositionCheck:
    """차이의 중앙값과 최댓값. 기대 값과 1m 넘게 다르면 `PositionMismatchError`."""
    distances = np.hypot(*checkpoint_offsets(atlas))
    median, largest = float(np.median(distances)), float(distances.max())
    if (
        abs(median - atlas.expected_median_m) > TOLERANCE_M
        or abs(largest - atlas.expected_max_m) > TOLERANCE_M
    ):
        raise PositionMismatchError(
            f"위치 확인 값이 다릅니다. 계산: 중앙값 {median:.1f}m, 최대 {largest:.1f}m / "
            f"기대: 중앙값 {atlas.expected_median_m:g}m, 최대 {atlas.expected_max_m:g}m"
        )
    return PositionCheck(points=distances.size, median_m=round(median), max_m=round(largest))


def drawn_percent(sheets: Sequence[Sheet], lon: FloatArray, lat: FloatArray) -> float:
    """WGS84의 점(육지 격자 중심) 가운데 지도가 그려지는 곳의 비율(%, 소수 첫째 자리)."""
    located = locate(sheets, *wgs84_to_tokyo(lon, lat))
    return round(float((located.sheet != NOT_DRAWN).mean()) * 100, 1)

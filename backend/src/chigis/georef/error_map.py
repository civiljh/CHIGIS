"""자동 기준점과의 어긋남을 EPSG:5179의 1km 칸에 펴 보인다 (ADR-0009).

칸마다 교차검증 어긋남을 거리 가중(가우스 σ 1km, 2km 안의 기준점만)으로 평균한다. 2km 안에
기준점이 없는 칸은 모름(None)이다. 이 값은 실제 오차나 정확도가 아니라 자동 기준점과의 어긋남이다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import analysis_to_lonlat_array
from chigis.histmap.georef import NOT_DRAWN, locate, wgs84_to_tokyo
from chigis.histmap.sheets import Sheet

FloatArray = NDArray[np.float64]

CELL_M: Final = 1000
REACH_M: Final = 2000
_SIGMA_M: Final = 1000.0
_LONLAT_DECIMALS: Final = 7

Corner = tuple[float, float]


@dataclass(frozen=True)
class ErrorCell:
    corners: tuple[Corner, Corner, Corner, Corner]
    """북서, 북동, 남동, 남서의 경위도."""
    now_m: int | None
    trial_m: int | None


def cell_origins(city: BaseGeometry) -> FloatArray:
    """중심이 시 경계 안인 칸의 왼쪽 아래 좌표 (N, 2). 북쪽 줄부터, 줄 안에서는 서쪽부터다."""
    west, south, east, north = city.bounds
    xs = np.arange(int(west // CELL_M), int(east // CELL_M) + 1) * CELL_M
    ys = np.arange(int(north // CELL_M), int(south // CELL_M) - 1, -1) * CELL_M
    grid_x, grid_y = np.meshgrid(xs, ys)
    x, y = grid_x.ravel().astype(np.float64), grid_y.ravel().astype(np.float64)
    inside = shapely.contains_xy(city, x + CELL_M / 2, y + CELL_M / 2)
    return np.column_stack([x[inside], y[inside]])


def drawn_cells(sheets: Sequence[Sheet], origins: FloatArray) -> NDArray[np.bool_]:
    """중심에 옛 지도가 그려지는 칸(P1의 `locate`)."""
    if len(origins) == 0:
        return np.zeros(0, dtype=bool)
    center = origins + CELL_M / 2
    lon, lat = analysis_to_lonlat_array(center[:, 0], center[:, 1])
    located = locate(sheets, *wgs84_to_tokyo(lon, lat))
    return np.asarray(located.sheet != NOT_DRAWN, dtype=bool)


def weighted_means(centers: FloatArray, positions: FloatArray, values: FloatArray) -> FloatArray:
    """자리마다 2km 안 값의 가우스 가중 평균. 2km 안에 아무것도 없으면 NaN.

    `positions`(M, 2)와 `values`(M, K)는 점의 자리와 값이다. 결과는 (N, K)다.
    """
    result = np.full((len(centers), values.shape[1]), np.nan)
    if len(positions) == 0:
        return result
    for number, center in enumerate(centers):
        distance = np.hypot(*(positions - center).T)
        near = distance <= REACH_M
        if near.any():
            weight = np.exp(-0.5 * (distance[near] / _SIGMA_M) ** 2)
            result[number] = weight @ values[near] / weight.sum()
    return result


def error_cells(
    city: BaseGeometry,
    sheets: Sequence[Sheet],
    positions: FloatArray,
    now: FloatArray,
    trial: FloatArray,
) -> list[ErrorCell]:
    """`positions`(M, 2, m)의 점마다 지금 방식과 시험판의 어긋남 크기 `now`·`trial`(m)."""
    origins = cell_origins(city)
    origins = origins[drawn_cells(sheets, origins)]
    if len(origins) == 0:
        return []
    means = weighted_means(origins + CELL_M / 2, positions, np.column_stack([now, trial]))
    steps = np.array([(0, 1), (1, 1), (1, 0), (0, 0)], dtype=np.float64) * CELL_M
    corners = (origins[:, None, :] + steps[None, :, :]).reshape(-1, 2)
    lon, lat = analysis_to_lonlat_array(corners[:, 0], corners[:, 1])
    lonlat = np.round(np.column_stack([lon, lat]), _LONLAT_DECIMALS).reshape(-1, 4, 2)
    cells = []
    for quad, (now_mean, trial_mean) in zip(lonlat, means, strict=True):
        northwest, northeast, southeast, southwest = (
            (float(x), float(y)) for x, y in quad.tolist()
        )
        cells.append(
            ErrorCell(
                corners=(northwest, northeast, southeast, southwest),
                now_m=None if np.isnan(now_mean) else round(float(now_mean)),
                trial_m=None if np.isnan(trial_mean) else round(float(trial_mean)),
            )
        )
    return cells

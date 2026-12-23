"""근접도 (ADR-0004): 같은 유형 유산까지의 거리 d로 `Σ 가중치 × exp(−d ÷ 감쇠 거리)`를 구한다.

거리 d는 격자 중심에서 유산 다각형까지의 거리(안이면 0)다. 거리표는 한 번만 만들어 두고, 검증과
불확실성 반복에서는 가중치와 감쇠 거리만 바꿔 다시 쓴다. 표의 모양은 (유산 수, 격자 수)다. 유산
하나의 거리가 한 줄로 이어져 쓰기·읽기가 빠르고, 유형마다 연속한 줄 묶음이 된다.
"""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.risk.errors import RiskComputationError
from chigis.risk.percentile import percentile_rank

FloatArray = NDArray[np.float64]
Float32Array = NDArray[np.float32]
IntArray = NDArray[np.int64]

# 한 번에 지수를 계산하는 격자 수. 작업 배열이 캐시에 들어가도록 작게 둔다.
CHUNK_CELLS = 4096


def site_distance_matrix(
    geometries: Sequence[BaseGeometry],
    center_easting: FloatArray,
    center_northing: FloatArray,
    jobs: int = 1,
) -> Float32Array:
    """유산 다각형에서 격자 중심까지의 거리(m). 모양은 (유산 수, 격자 수), float32다.

    다각형 안의 중심은 0이다. shapely는 거리 계산 중 GIL을 놓으므로 스레드로 나눌 수 있다.
    """
    points = np.asarray(shapely.points(center_easting, center_northing), dtype=object)
    matrix = np.empty((len(geometries), points.size), dtype=np.float32)

    def fill(site: int) -> None:
        matrix[site] = shapely.distance(geometries[site], points)

    if jobs <= 1 or len(geometries) < 2:
        for site in range(len(geometries)):
            fill(site)
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            list(pool.map(fill, range(len(geometries))))
    if not np.isfinite(matrix).all():
        raise RiskComputationError("유산까지의 거리에 유한하지 않은 값이 있습니다.")
    return matrix


def proximity_raw(distance: Float32Array, weights: FloatArray, decay_m: float) -> FloatArray:
    """격자마다 `Σ 가중치 × exp(−거리 ÷ 감쇠 거리)`. `distance`는 (유산 수, 격자 수)다.

    유산 순서대로 차례로 더하므로 격자 묶음을 어떻게 나누든 격자 하나의 값은 같다. 가중치가 0인
    유산은 합에 아무것도 더하지 않는다.
    """
    if distance.shape[0] != weights.size:
        raise RiskComputationError("거리표의 유산 수와 가중치 수가 다릅니다.")
    if not decay_m > 0:
        raise RiskComputationError("감쇠 거리는 0보다 커야 합니다.")
    cell_count = distance.shape[1]
    result = np.zeros(cell_count, dtype=np.float64)
    active = np.flatnonzero(weights > 0)
    if active.size == 0:
        return result
    factor = -1.0 / decay_m
    for start in range(0, cell_count, CHUNK_CELLS):
        stop = min(start + CHUNK_CELLS, cell_count)
        decayed = np.exp(distance[active, start:stop].astype(np.float64) * factor)
        decayed *= weights[active, None]
        result[start:stop] = decayed.sum(axis=0)
    return result


def proximity_percentile(distance: Float32Array, weights: FloatArray, decay_m: float) -> FloatArray:
    """근접도 요소 값(0–100 백분위)."""
    return percentile_rank(proximity_raw(distance, weights, decay_m))


def nearest_site(distance: Float32Array) -> tuple[Float32Array, IntArray]:
    """격자마다 가장 가까운 유산까지의 거리와 그 유산의 번호. 같으면 번호가 작은 쪽이다."""
    index = np.argmin(distance, axis=0).astype(np.int64)
    nearest = np.take_along_axis(distance, index[None, :], axis=0)[0]
    return np.asarray(nearest, dtype=np.float32), index

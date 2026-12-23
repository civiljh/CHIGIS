"""표고 래스터에서 경사와 주변 고도 차이를 구하는 순수 함수.

- 입력 배열은 북쪽이 위인 정사각형 화소(화소 크기 `pixel_size_m`)의 표고(m)다.
- 계산할 수 없는 자리는 NaN으로 둔다. 배열 가장자리, 이웃에 NaN·무한대가 있는 자리가 그렇다.
  평균이나 0으로 채우지 않는다.
- 반경 안의 판단은 "화소 중심까지의 거리 ≤ 반경"이다. 원 둘레 위의 화소도 포함한다.
"""

import math
from typing import Final

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import minimum_filter1d

FloatArray = NDArray[np.float64]
Elevation = NDArray[np.float32] | NDArray[np.float64]
# (행 오프셋 dy, 그 행에서 가운데로부터 좌우로 포함되는 화소 수). dy는 -반경..+반경 순서다.
Runs = tuple[tuple[int, int], ...]

# 반경이 화소 크기의 정수배일 때 원 둘레 위의 화소(예: 반경 20화소의 (12, 16))가
# 부동소수점 오차로 빠지지 않게 하는 여유.
_TOLERANCE: Final = 1e-9


def disk_runs(radius_m: float, pixel_size_m: float) -> Runs:
    """반경 안에 들어오는 화소를 행별 연속 구간으로 나타낸다."""
    if radius_m <= 0 or pixel_size_m <= 0:
        raise ValueError("반경과 화소 크기는 0보다 커야 합니다.")
    radius_px = radius_m / pixel_size_m
    reach = math.floor(radius_px + _TOLERANCE)
    limit = radius_px * radius_px + _TOLERANCE
    return tuple(
        (dy, math.floor(math.sqrt(max(0.0, limit - dy * dy)))) for dy in range(-reach, reach + 1)
    )


def disk_footprint(radius_m: float, pixel_size_m: float) -> NDArray[np.bool_]:
    """반경 안에 들어오는 화소의 모양(가운데가 기준 화소인 정사각형 마스크)."""
    runs = disk_runs(radius_m, pixel_size_m)
    reach = len(runs) // 2
    mask = np.zeros((2 * reach + 1, 2 * reach + 1), dtype=np.bool_)
    for dy, half in runs:
        mask[reach + dy, reach - half : reach + half + 1] = True
    return mask


def horn_slope_deg(elevation: Elevation, pixel_size_m: float) -> FloatArray:
    """Horn(3×3) 방법의 경사(°). 가장자리 한 겹은 NaN이다."""
    z = np.asarray(elevation, dtype=np.float64)
    slope = np.full(z.shape, np.nan)
    if z.shape[0] < 3 or z.shape[1] < 3:
        return slope
    nw, n, ne = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    w, e = z[1:-1, :-2], z[1:-1, 2:]
    sw, s, se = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    dz_dx = ((ne + 2 * e + se) - (nw + 2 * w + sw)) / (8 * pixel_size_m)
    dz_dy = ((sw + 2 * s + se) - (nw + 2 * n + ne)) / (8 * pixel_size_m)
    slope[1:-1, 1:-1] = np.degrees(np.arctan(np.hypot(dz_dx, dz_dy)))
    return slope


def _by_half_width(runs: Runs) -> dict[int, list[int]]:
    groups: dict[int, list[int]] = {}
    for dy, half in runs:
        groups.setdefault(half, []).append(dy)
    return groups


def _window_sum(values: FloatArray, runs: Runs) -> FloatArray:
    """창이 배열 안에 온전히 들어오는 자리(가장자리 reach 겹 제외)의 합."""
    reach = len(runs) // 2
    rows, cols = values.shape
    cumulative = np.zeros((rows, cols + 1))
    np.cumsum(values, axis=1, out=cumulative[:, 1:])
    total = np.zeros((rows - 2 * reach, cols - 2 * reach))
    for half, offsets in _by_half_width(runs).items():
        band = (
            cumulative[:, reach + half + 1 : cols - reach + half + 1]
            - cumulative[:, reach - half : cols - reach - half]
        )
        for dy in offsets:
            total += band[reach + dy : rows - reach + dy]
    return total


def _window_min(filled: FloatArray, runs: Runs) -> FloatArray:
    reach = len(runs) // 2
    rows, cols = filled.shape
    lowest = np.full((rows - 2 * reach, cols - 2 * reach), np.inf)
    for half, offsets in _by_half_width(runs).items():
        row_min = minimum_filter1d(filled, size=2 * half + 1, axis=1, mode="nearest")
        row_min = row_min[:, reach : cols - reach]
        for dy in offsets:
            np.minimum(lowest, row_min[reach + dy : rows - reach + dy], out=lowest)
    return lowest


def disk_min_mean(
    elevation: Elevation, radius_m: float, pixel_size_m: float
) -> tuple[FloatArray, FloatArray]:
    """각 화소를 중심으로 한 원 안(중심 화소 포함)의 최저 표고와 평균 표고.

    원이 배열 밖으로 나가거나 원 안에 NaN·무한대가 있으면 그 자리는 NaN이다.
    """
    values = np.asarray(elevation, dtype=np.float64)
    runs = disk_runs(radius_m, pixel_size_m)
    reach = len(runs) // 2
    rows, cols = values.shape
    lowest = np.full(values.shape, np.nan)
    mean = np.full(values.shape, np.nan)
    if rows <= 2 * reach or cols <= 2 * reach:
        return lowest, mean

    valid = np.isfinite(values)
    pixel_count = sum(2 * half + 1 for _, half in runs)
    inner_mean = _window_sum(np.where(valid, values, 0.0), runs) / pixel_count
    inner_low = _window_min(np.where(valid, values, np.inf), runs)
    if not valid.all():
        touches_invalid = _window_sum((~valid).astype(np.float64), runs) > 0.5
        inner_mean[touches_invalid] = np.nan
        inner_low[touches_invalid] = np.nan
    inner = (slice(reach, rows - reach), slice(reach, cols - reach))
    mean[inner] = inner_mean
    lowest[inner] = inner_low
    return lowest, mean


def relief_tpi(
    elevation: Elevation, radius_m: float, pixel_size_m: float
) -> tuple[FloatArray, FloatArray]:
    """화소별 (표고 − 원 안 최저 표고, 표고 − 원 안 평균 표고)."""
    values = np.asarray(elevation, dtype=np.float64)
    lowest, mean = disk_min_mean(values, radius_m, pixel_size_m)
    return values - lowest, values - mean

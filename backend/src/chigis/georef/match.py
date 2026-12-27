"""창마다 옛 지도의 방향장을 표고 방향장에 맞춰, 지금 방식에서 얼마나 옮겨야 하는지 잰다.

점수는 `Re Σ conj(옛)·표고 / √(Σ|옛|²·창 안의 Σ|표고|²)`이다. 이동량 (dx, dy)는 옛 지도의 화소 p에
있는 선이 지금 방식으로는 `p + 이동량` 자리의 지형과 맞는다는 뜻이다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal

import numpy as np
from numpy.typing import NDArray

from chigis.georef.settings import GeorefSettings
from chigis.histmap.sheets import Sheet

if TYPE_CHECKING:
    # field는 rasterio와 scipy.ndimage를 읽는다. 서버는 이 모듈의 이름만 쓰므로 가져오지 않는다.
    from chigis.georef.field import Field

FloatArray = NDArray[np.float64]
Reason = Literal["weak", "ambiguous", "outlier"]

_ENERGY_FLOOR: Final = 1e-6
"""창 안의 표고 방향이 거의 없으면(바다, 평지) 나누는 값이 0이 되지 않게 한다."""
_SECOND_FLOOR: Final = 1e-3


@dataclass(frozen=True)
class Window:
    row: int
    col: int
    """1부터 센 창의 차례."""
    x: float
    y: float
    """창 가운데의 원본 화소."""
    dx: float
    dy: float
    """이동량(원본 화소)."""
    peak: float
    second: float
    contrast: float


@dataclass(frozen=True)
class Peak:
    dx: float
    dy: float
    """찾는 범위의 가운데에서 잰 자리(줄인 화소)."""
    peak: float
    second: float
    contrast: float


_NO_SIGNAL: Final = Peak(0.0, 0.0, 0.0, 0.0, 0.0)


def window_origins(sheet: Sheet, settings: GeorefSettings) -> list[tuple[int, int, int, int]]:
    """도곽 안쪽에 놓는 창의 (행, 열, x0, y0). x0·y0은 줄인 화소의 왼쪽 위 자리다."""
    scale, half = settings.scale, settings.window // 2
    inset = half + settings.search + settings.frame_margin
    left = max(sheet.top_left[0], sheet.bottom_left[0]) / scale
    right = min(sheet.top_right[0], sheet.bottom_right[0]) / scale
    top = max(sheet.top_left[1], sheet.top_right[1]) / scale
    bottom = min(sheet.bottom_left[1], sheet.bottom_right[1]) / scale
    centers_y = np.arange(top + inset, bottom - inset, settings.step)
    centers_x = np.arange(left + inset, right - inset, settings.step)
    return [
        (row, col, int(cx) - half, int(cy) - half)
        for row, cy in enumerate(centers_y, start=1)
        for col, cx in enumerate(centers_x, start=1)
    ]


def _box_sums(values: FloatArray, size: int) -> FloatArray:
    """모든 size×size 창의 합. 첫 (행, 열)의 창이 왼쪽 위다."""
    total = np.zeros((values.shape[0] + 1, values.shape[1] + 1))
    total[1:, 1:] = values.cumsum(axis=0).cumsum(axis=1)
    boxes = total[size:, size:] - total[:-size, size:] - total[size:, :-size]
    boxes += total[:-size, :-size]
    return np.asarray(np.clip(boxes, 0.0, None), dtype=np.float64)


def score_surface(search: "Field", template: "Field") -> FloatArray:
    """찾는 범위의 자리마다의 점수. 무늬가 없으면 모두 0이다."""
    from scipy import signal

    size = search.shape[0] - template.shape[0] + 1
    reference = template.astype(np.complex128)
    norm = float(np.sum(np.abs(reference) ** 2))
    if norm <= 0:
        return np.zeros((size, size))
    wide = search.astype(np.complex128)
    matched = signal.fftconvolve(wide, np.conj(reference[::-1, ::-1]), mode="valid").real
    energy = _box_sums(np.abs(wide) ** 2, template.shape[0])
    return np.asarray(matched / np.sqrt(np.maximum(energy, _ENERGY_FLOOR) * norm), dtype=np.float64)


def _parabola(before: float, top: float, after: float) -> float:
    """세 점을 지나는 포물선의 꼭대기가 가운데에서 떨어진 거리."""
    curve = before - 2 * top + after
    return 0.0 if curve >= 0 else 0.5 * (before - after) / curve


def find_peak(score: FloatArray, search: int, radius: int) -> Peak:
    """가장 높은 자리를 화소보다 잘게 찾고, 그 밖의 자리와 견준 대비를 잰다."""
    if not np.any(np.abs(score) > 0):
        return _NO_SIGNAL
    row, col = (int(v) for v in np.unravel_index(np.argmax(score), score.shape))
    peak = float(score[row, col])
    rows, columns = np.ogrid[0 : score.shape[0], 0 : score.shape[1]]
    rest = score[(np.abs(rows - row) > radius) | (np.abs(columns - col) > radius)]
    if rest.size == 0 or not np.std(rest) > 0:
        return _NO_SIGNAL
    contrast = (peak - float(np.mean(rest))) / float(np.std(rest))
    dy, dx = float(row - search), float(col - search)
    if 0 < row < score.shape[0] - 1:
        dy += _parabola(float(score[row - 1, col]), peak, float(score[row + 1, col]))
    if 0 < col < score.shape[1] - 1:
        dx += _parabola(float(score[row, col - 1]), peak, float(score[row, col + 1]))
    return Peak(dx, dy, peak, float(np.max(rest)), contrast)


def match_windows(
    sheet: Sheet, old: "Field", new: "Field", settings: GeorefSettings
) -> list[Window]:
    """도엽의 모든 창을 맞춘다. 창의 순서는 (행, 열)이다."""
    size, reach, scale = settings.window, settings.search, settings.scale
    windows: list[Window] = []
    for row, col, x0, y0 in window_origins(sheet, settings):
        search = new[y0 - reach : y0 + size + reach, x0 - reach : x0 + size + reach]
        template = old[y0 : y0 + size, x0 : x0 + size]
        peak = find_peak(score_surface(search, template), reach, settings.peak_radius)
        center = (scale * size - 1) / 2
        windows.append(
            Window(
                row=row,
                col=col,
                x=scale * x0 + center,
                y=scale * y0 + center,
                dx=scale * peak.dx,
                dy=scale * peak.dy,
                peak=peak.peak,
                second=peak.second,
                contrast=peak.contrast,
            )
        )
    return windows


def rejection_reasons(windows: Sequence[Window], settings: GeorefSettings) -> list[Reason | None]:
    """창마다 버리는 까닭. 차례대로 weak, ambiguous, outlier이며 쓰는 창은 None이다."""
    reasons: list[Reason | None] = []
    for window in windows:
        if window.contrast <= settings.min_contrast:
            reasons.append("weak")
        elif window.peak / max(window.second, _SECOND_FLOOR) <= settings.min_ratio:
            reasons.append("ambiguous")
        else:
            reasons.append(None)
    kept = [number for number, reason in enumerate(reasons) if reason is None]
    if not kept:
        return reasons
    shifts = np.array([(windows[n].dx, windows[n].dy) for n in kept])
    middle = np.median(shifts, axis=0)
    spread = np.median(np.abs(shifts - middle), axis=0) * settings.mad_scale + settings.mad_floor_px
    far = np.any(np.abs(shifts - middle) > settings.outlier_factor * spread, axis=1)
    for number, outlier in zip(kept, far, strict=True):
        if outlier:
            reasons[number] = "outlier"
    return reasons

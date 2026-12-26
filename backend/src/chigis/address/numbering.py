"""건물번호와 도로를 따라간 거리의 관계. 번호 1은 약 10m다. 좌표는 EPSG:5179(m).

한 도로에서 자리를 아는 주소(`Known`)로 도로의 방향과 번호의 어긋남을 맞추고(`Line`),
모르는 번호의 자리를 어림한다(`along`).
"""

from dataclasses import dataclass
from typing import Literal, NamedTuple

import numpy as np

from chigis.address.roads import FloatArray, Road
from chigis.address.settings import (
    DIRECTION_SPAN,
    NEAR_SUB,
    NUMBER_M,
    OUTLIER_FACTOR,
    OUTLIER_M,
    SNAP_M,
)

How = Literal["same", "shape", "shape0", "between", "beyond"]


@dataclass(frozen=True, eq=False)
class Known:
    """한 도로에서 자리를 아는 주소들. 차례는 파일의 차례(도로명코드·본번·부번)다."""

    main: FloatArray
    sub: FloatArray
    xy: FloatArray
    """(N, 2)"""

    def __len__(self) -> int:
        return len(self.main)

    def only(self, mask: np.ndarray) -> "Known":
        return Known(self.main[mask], self.sub[mask], self.xy[mask])


NO_KNOWN = Known(np.zeros(0), np.zeros(0), np.zeros((0, 2)))


class Along(NamedTuple):
    how: How
    xy: FloatArray
    reach: float
    """아는 번호까지의 거리(m). 번호가 하나도 없으면 무한대."""
    over: float
    """도로 끝 밖으로 벗어난 길이나, 모양을 모르는 틈의 길이(m)."""


def _misfit(distance: FloatArray, number: FloatArray) -> float:
    """거리에서 번호 × 10m를 뺀 값이 얼마나 흩어지는지(중앙절대편차)."""
    rest = distance - number * NUMBER_M
    return float(np.median(np.abs(rest - np.median(rest))))


def _numbers_go_up(
    road: Road, number: FloatArray, distance: FloatArray, start: FloatArray | None
) -> bool:
    """선의 앞쪽이 작은 번호인지. 아는 번호가 없으면 갈라지는 자리, 그것도 없으면 서남 → 동북."""
    backwards = road.length - distance
    if len(number) >= 2 and np.ptp(number) >= DIRECTION_SPAN:
        return _misfit(distance, number) <= _misfit(backwards, number)
    if len(number):
        forward_gap = abs(np.median(distance - number * NUMBER_M))
        return bool(forward_gap <= abs(np.median(backwards - number * NUMBER_M)))
    if start is not None:
        head, tail = road.at(0.0) - start, road.at(road.length) - start
        return bool(np.hypot(*head) <= np.hypot(*tail))
    return bool((road.at(road.length) - road.at(0.0)).sum() >= 0)


def _without_outliers(number: FloatArray, distance: FloatArray) -> tuple[FloatArray, FloatArray]:
    """번호와 거리가 크게 어긋난 곳(다른 도로에 붙은 건물 등)을 뺀다."""
    if len(number) < 3:
        return number, distance
    rest = distance - number * NUMBER_M
    gap = np.abs(rest - np.median(rest))
    keep = gap <= max(OUTLIER_M, OUTLIER_FACTOR * np.median(gap))
    return number[keep], distance[keep]


class Line:
    """번호 → 도로를 따라간 거리."""

    def __init__(
        self,
        road: Road,
        known: Known = NO_KNOWN,
        start: FloatArray | None = None,
        up: bool | None = None,
    ) -> None:
        number, distance = self._beside_road(road, known)
        self.road = road
        self.has_known = len(number) > 0
        self.up = up if up is not None else _numbers_go_up(road, number, distance, start)
        travelled = distance if self.up else road.length - distance
        number, travelled = _without_outliers(number, travelled)
        self.numbers = np.unique(number)
        self.offsets = np.zeros(0)
        if len(self.numbers):
            # 번호가 커지면 거리도 커지도록 누적 최댓값을 쓴다.
            medians = [np.median(travelled[number == value]) for value in self.numbers]
            self.offsets = np.maximum.accumulate(medians)
        self.spread = float("nan")
        if len(self.numbers) >= 3:
            self.spread = _misfit(self.offsets, self.numbers)

    @staticmethod
    def _beside_road(road: Road, known: Known) -> tuple[FloatArray, FloatArray]:
        """도로 곁에 있는 아는 주소의 (번호, 선을 따라간 거리). 부번이 작은 것을 먼저 쓴다."""
        use = known.sub <= NEAR_SUB
        if not use.any():
            use[:] = True
        if not use.any():
            return np.zeros(0), np.zeros(0)
        distance, gap = road.where(known.xy[use])
        near = gap <= SNAP_M
        return known.main[use][near], distance[near]

    def at(self, main: float) -> tuple[FloatArray, float, float]:
        """(자리, 가장 가까운 아는 번호까지 m, 선 밖으로 벗어난 길이나 이은 틈의 길이 m)."""
        travelled, reach = self._travelled(main)
        length = self.road.length
        over = max(0.0, -travelled, travelled - length)
        travelled = float(np.clip(travelled, 0, length))
        distance = travelled if self.up else length - travelled
        return self.road.at(distance), reach, max(over, self.road.hole(distance))

    def _travelled(self, main: float) -> tuple[float, float]:
        numbers, offsets = self.numbers, self.offsets
        if not len(numbers):
            return main * NUMBER_M, float("inf")
        index = int(np.searchsorted(numbers, main))
        below, above = numbers[max(index - 1, 0)], numbers[min(index, len(numbers) - 1)]
        reach = float(min(abs(main - below), abs(main - above)) * NUMBER_M)
        if numbers[0] <= main <= numbers[-1]:
            return float(np.interp(main, numbers, offsets)), reach
        if main < numbers[0]:
            return float(offsets[0] - (numbers[0] - main) * NUMBER_M), reach
        return float(offsets[-1] + (main - numbers[-1]) * NUMBER_M), reach


def between(values: FloatArray, target: float, xy: FloatArray) -> tuple[FloatArray, float, bool]:
    """앞뒤 값 사이를 고르게 나눈 자리, 가까운 쪽까지의 값 차이, 앞뒤가 다 있는지."""
    low, high = np.flatnonzero(values <= target), np.flatnonzero(values >= target)
    if len(low) and len(high):
        before, after = low[np.argmax(values[low])], high[np.argmin(values[high])]
        lower, upper = values[before], values[after]
        weight = 0.5 if lower == upper else (target - lower) / (upper - lower)
        point = xy[before] * (1 - weight) + xy[after] * weight
        return point, float(min(target - lower, upper - target)), True
    closest = np.argmin(np.abs(values - target))
    return xy[closest], float(abs(values[closest] - target)), False


def along(main: int, sub: int, known: Known, line: Line | None) -> Along | None:
    """같은 도로의 아는 번호로 어림한 자리. 쓸 것이 없으면 None."""
    same = known.main == main
    if same.any():
        point, gap, _ = between(known.sub[same], sub, known.xy[same])
        return Along("same", point, gap * NUMBER_M, 0.0)
    if line is not None:
        point, reach, over = line.at(main)
        return Along("shape" if line.has_known else "shape0", point, reach, over)
    if len(known):
        point, gap, both = between(known.main, main, known.xy)
        return Along("between" if both else "beyond", point, gap * NUMBER_M, 0.0)
    return None

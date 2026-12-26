"""예상 오차표: 후보를 만든 방법과 조건(칸)마다 숨긴 시험에서 잰 거리의 90% 값."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Final, NamedTuple

import numpy as np

from chigis.address.settings import BANDS_M, MARGIN_M, MIN_KNOWN

Cell = tuple[str | int, ...]
"""방법 이름 뒤에 조건을 차례로 붙인다. 뒤의 조건부터 떼어 더 넓은 칸을 찾는다."""
PERCENTILE: Final = 90


def error_table(rows: Iterable[tuple[Cell, float, int]]) -> dict[Cell, float]:
    """(칸, 거리, 아는 주소의 차례) → 칸과 그 앞부분마다의 90% 값.

    서로 다른 아는 주소가 `MIN_KNOWN`곳보다 적은 칸은 넣지 않는다.
    """
    groups: dict[Cell, list[tuple[float, int]]] = defaultdict(list)
    for cell, error, known in rows:
        for length in range(1, len(cell) + 1):
            groups[cell[:length]].append((error, known))
    return {
        cell: float(np.percentile([error for error, _ in values], PERCENTILE))
        for cell, values in groups.items()
        if len({known for _, known in values}) >= MIN_KNOWN
    }


def expected_error(table: Mapping[Cell, float], cell: Cell) -> float:
    """오차표의 값. 칸이 없으면 뒤의 조건을 하나씩 떼어 찾고, 그래도 없으면 무한대."""
    while cell not in table and len(cell) > 1:
        cell = cell[:-1]
    return table.get(cell, float("inf"))


def band(expected: float) -> int | None:
    """화면에 밝히는 거리(150·300·500m). 그보다 크면 None(자리를 주지 않는다)."""
    return next((limit for limit in BANDS_M if expected + MARGIN_M <= limit), None)


class BandResult(NamedTuple):
    """밝히는 거리 하나에서 숨긴 시험이 몇 번이었고 그 안에 몇 번 들었는지."""

    within_m: int
    size: int
    """그 거리를 밝힌 시험의 수."""
    inside: int

    @property
    def inside_percent(self) -> float | None:
        return round(100 * self.inside / self.size, 1) if self.size else None


def hidden_bands(trials: Sequence[tuple[float, float]]) -> list[BandResult]:
    """`trials`: 시험마다 (고른 후보의 예상 오차, 실제 거리). 후보가 없으면 예상 오차가 무한대."""
    results = []
    for limit in BANDS_M:
        errors = [error for expected, error in trials if band(expected) == limit]
        results.append(BandResult(limit, len(errors), sum(error <= limit for error in errors)))
    return results

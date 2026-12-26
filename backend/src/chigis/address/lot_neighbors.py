"""지번이 가까운 곳의 자리. 믿을 만한 자리를 법정동·리와 산 여부로 모은다. 좌표는 EPSG:5179(m)."""

from collections import defaultdict
from collections.abc import Mapping
from typing import NamedTuple

import numpy as np

from chigis.address.records import Key
from chigis.address.roads import FloatArray
from chigis.address.settings import LOT_NEIGHBOURS, LOT_SUB_CAP, LOT_SUB_WEIGHT


class LotId(NamedTuple):
    town_code: str
    mountain: int
    lot_main: int
    lot_sub: int


class Neighbourhood(NamedTuple):
    xy: FloatArray
    """가까운 셋의 가운데(좌표별 중앙값)."""
    gap: float
    """가장 가까운 곳의 본번 차이."""
    scatter: float
    """가운데에서 셋까지 거리의 중앙값(m)."""


class LotNeighbours:
    def __init__(self, positions: Mapping[Key, FloatArray], lot_of: Mapping[Key, LotId]) -> None:
        """`positions`의 차례가 같은 거리의 순서를 정한다."""
        groups: dict[tuple[str, int], list[tuple[float, ...]]] = defaultdict(list)
        for key, xy in positions.items():
            lot = lot_of[key]
            row = (lot.lot_main, lot.lot_sub, int(key.road_code), xy[0], xy[1])
            groups[lot.town_code, lot.mountain].append(row)
        self._groups = {group: np.array(rows, float) for group, rows in groups.items()}

    def near(self, lot: LotId, hidden_road: str | None) -> Neighbourhood | None:
        """`hidden_road`의 자리는 빼고 고른다(그 도로를 모르는 처지를 흉내 낼 때)."""
        rows = self._groups.get((lot.town_code, lot.mountain))
        if rows is None:
            return None
        if hidden_road is not None:
            rows = rows[rows[:, 2] != int(hidden_road)]
        if not len(rows):
            return None
        sub_gap = np.minimum(np.abs(rows[:, 1] - lot.lot_sub) * LOT_SUB_WEIGHT, LOT_SUB_CAP)
        order = np.argsort(np.abs(rows[:, 0] - lot.lot_main) + sub_gap, kind="stable")
        chosen = order[:LOT_NEIGHBOURS]
        points = rows[chosen, 3:]
        centre = np.median(points, 0)
        scatter = float(np.median(np.hypot(*(points - centre).T)))
        return Neighbourhood(centre, float(abs(rows[chosen[0], 0] - lot.lot_main)), scatter)

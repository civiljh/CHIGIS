"""법정동·리의 범위. 자리를 아는 주소(건물과 150m 어림)를 둘러싼 네모이며 공식 경계가 아니다.

좌표는 EPSG:5179(m)이고 네모에는 여백을 더하지 않는다. 자리를 아는 곳이 다섯 곳보다 적은 동·리는
읍·면·동 전체의 네모를 쓴다.
"""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import numpy as np

from chigis.address.records import Key
from chigis.address.roads import FloatArray
from chigis.address.settings import AREA_MIN_POINTS


class AreaError(Exception):
    """읍·면·동에 자리를 아는 주소가 하나도 없어 범위를 만들 수 없다."""


@dataclass(frozen=True, eq=False)
class Area:
    kind: Literal["town", "district"]
    name: str
    """'인왕동', '감포읍 전촌리', 읍·면·동 범위면 '감포읍'."""
    box: FloatArray
    """[x0, y0, x1, y1]."""


def _box(points: list[FloatArray]) -> FloatArray:
    array = np.array(points)
    return np.concatenate([array.min(0), array.max(0)])


def town_areas(
    positions: Mapping[Key, FloatArray],
    town_of: Mapping[Key, str],
    towns: Mapping[str, tuple[str, str]],
) -> dict[str, Area]:
    """`town_of`의 법정동코드마다 범위. `towns`는 코드 → (읍·면·동, 리)."""
    by_town: dict[str, list[FloatArray]] = defaultdict(list)
    by_district: dict[str, list[FloatArray]] = defaultdict(list)
    for key, xy in positions.items():
        town = town_of[key]
        by_town[town].append(xy)
        by_district[towns[town][0]].append(xy)
    areas = {}
    for town in set(town_of.values()):
        district, ri = towns[town]
        known = by_town.get(town, [])
        if len(known) >= AREA_MIN_POINTS:
            name = f"{district} {ri}" if ri else district
            areas[town] = Area("town", name, _box(known))
        elif by_district.get(district):
            areas[town] = Area("district", district, _box(by_district[district]))
        else:
            raise AreaError(f"{district}에 자리를 아는 주소가 없어 범위를 만들 수 없습니다.")
    return areas

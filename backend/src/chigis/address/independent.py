"""따로 만든 자료(OSM의 번지)와 견준 결과. 자리를 만드는 데에는 쓰지 않고 확인에만 쓴다."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Final, Literal, NamedTuple

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

from chigis.address.records import HouseRow, Key
from chigis.address.roads import FloatArray
from chigis.address.settings import BANDS_M, BUILDING_WITHIN_M
from chigis.geo.crs import lonlat_to_analysis_array

GivenSource = Literal["building", "estimate"]


class Given(NamedTuple):
    """자리를 준 주소 하나."""

    source: GivenSource
    within_m: int
    xy: FloatArray


class Group(NamedTuple):
    source: GivenSource
    within_m: int
    size: int
    """자리를 주었고 OSM 번지가 있는 주소의 수."""
    inside_count: int
    median_m: int | None


GROUPS: Final[tuple[tuple[GivenSource, int], ...]] = (
    ("building", BUILDING_WITHIN_M),
    *(("estimate", limit) for limit in BANDS_M),
)


def _houses(
    houses: Sequence[HouseRow], known: Mapping[Key, object], city: BaseGeometry
) -> dict[Key, FloatArray]:
    """주소마다 시 안의 OSM 번지 자리(여럿이면 좌표별 중앙값)."""
    if not houses:
        return {}
    lon = np.array([house.lon for house in houses], float)
    lat = np.array([house.lat for house in houses], float)
    east, north = lonlat_to_analysis_array(lon, lat)
    inside = shapely.contains_xy(city, east, north)
    points: dict[Key, list[FloatArray]] = defaultdict(list)
    for house, x, y, within in zip(houses, east, north, inside, strict=True):
        if within and house.key in known:
            points[house.key].append(np.array([x, y]))
    return {key: np.median(found, 0) for key, found in points.items()}


def compare_houses(
    houses: Sequence[HouseRow],
    addresses: Mapping[Key, object],
    given: Mapping[Key, Given],
    city: BaseGeometry,
) -> list[Group]:
    """근거와 거리마다 OSM 번지까지의 거리. `city`는 EPSG:5179이며 자리를 주지 않은 주소는 뺀다."""
    found = _houses(houses, addresses, city)
    distances: dict[tuple[str, int], list[float]] = defaultdict(list)
    for key, point in found.items():
        place = given.get(key)
        if place is not None:
            distances[place.source, place.within_m].append(float(np.hypot(*(place.xy - point))))
    groups = []
    for source, within_m in GROUPS:
        values = distances.get((source, within_m), [])
        median = round(float(np.median(values))) if values else None
        inside = sum(value <= within_m for value in values)
        groups.append(Group(source, within_m, len(values), inside, median))
    return groups

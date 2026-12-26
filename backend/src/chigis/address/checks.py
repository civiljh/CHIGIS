"""세 자료의 품질 검사. 수집(`chigis fetch`)과 자리 만들기가 함께 쓰는 순수 함수다.

`fail`은 자리를 만들 수 없는 어긋남(겹친 주소, 목록에 없는 코드나 도로), `warn`은 확인이 필요한
값(우편번호의 모양, 시 밖의 좌표)이다.
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Final

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

from chigis.address.records import AddressRow, BuildingRow, HouseRow, Key, LotRow, Names, RoadLine
from chigis.catalog.quality import (
    CheckStatus,
    QualityCheck,
    check_count_change,
    check_not_empty,
    make_check,
    skipped,
)
from chigis.geo.crs import lonlat_to_analysis_array

_POSTAL: Final = re.compile(r"[0-9]{5}")
_NO_JUSO: Final = "주소 목록(juso_addresses)을 먼저 받아야 합니다"
_NO_CITY: Final = "경주시 경계(osm_gyeongju)를 먼저 받아야 합니다"


def _none_left(
    check_id: str,
    bad: Sequence[str],
    expected: str,
    ok: str,
    problem: str,
    *,
    severity: CheckStatus = "fail",
) -> QualityCheck:
    """`bad`가 비었으면 통과, 아니면 `severity`."""
    if not bad:
        return make_check(check_id, "pass", 0, expected, ok)
    return make_check(check_id, severity, len(bad), expected, f"{problem}: {len(bad):,}건", bad)


def _key_text(key: Key) -> str:
    under = " 지하" if key.underground else ""
    return f"{key.road_code} {key.main}-{key.sub}{under}"


def _duplicates(keys: Iterable[Key]) -> list[str]:
    seen: set[Key] = set()
    repeated = []
    for key in keys:
        if key in seen:
            repeated.append(_key_text(key))
        seen.add(key)
    return repeated


def _unique(keys: Iterable[Key]) -> QualityCheck:
    return _none_left(
        "unique_keys",
        _duplicates(keys),
        "도로명코드·지하·본번·부번이 겹치지 않음",
        "겹치는 주소가 없습니다.",
        "같은 주소가 두 번 있습니다",
    )


def juso_checks(
    addresses: Sequence[AddressRow],
    lots: Sequence[LotRow],
    names: Names,
    previous: Mapping[str, int] | None,
) -> list[QualityCheck]:
    have = {row.key for row in addresses}
    codes = {row.road_code for row in addresses} | {row.road_code for row in lots}
    towns = {row.town_code for row in addresses} | {row.town_code for row in lots}
    return [
        check_not_empty(len(addresses)),
        _unique(row.key for row in addresses),
        _none_left(
            "road_codes_named",
            sorted(codes - names.roads.keys()),
            "모든 도로명코드가 이름 목록에 있음",
            "도로명코드의 이름이 모두 있습니다.",
            "이름이 없는 도로명코드가 있습니다",
        ),
        _none_left(
            "town_codes_named",
            sorted(towns - names.towns.keys()),
            "모든 법정동코드가 이름 목록에 있음",
            "법정동코드의 이름이 모두 있습니다.",
            "이름이 없는 법정동코드가 있습니다",
        ),
        _none_left(
            "postal_codes",
            [_key_text(r.key) for r in addresses if not _POSTAL.fullmatch(r.postal_code)],
            "우편번호가 다섯 자리 숫자",
            "우편번호가 모두 다섯 자리입니다.",
            "우편번호가 다섯 자리가 아닌 주소가 있습니다",
            severity="warn",
        ),
        _none_left(
            "lots_refer",
            [_key_text(row.key) for row in lots if row.key not in have],
            "관련 지번이 주소 목록에 있는 주소를 가리킴",
            "관련 지번이 모두 주소를 가리킵니다.",
            "없는 주소를 가리키는 관련 지번이 있습니다",
        ),
        check_count_change({"addresses": len(addresses), "lots": len(lots)}, previous),
    ]


def _outside(
    check_id: str, points: Sequence[tuple[float, float]], city: BaseGeometry | None, what: str
) -> QualityCheck:
    """경도·위도의 점이 모두 시 경계(EPSG:5179) 안인지."""
    if city is None:
        return skipped(check_id, _NO_CITY)
    lon = np.array([p[0] for p in points], float)
    lat = np.array([p[1] for p in points], float)
    east, north = lonlat_to_analysis_array(lon, lat)
    inside = shapely.contains_xy(city, east, north)
    bad = [f"{lon[i]:.6f}, {lat[i]:.6f}" for i in np.flatnonzero(~inside)]
    return _none_left(
        check_id,
        bad,
        f"{what} 좌표가 모두 경주시 안",
        f"{what} 좌표가 모두 경주시 안입니다.",
        f"{what} 좌표가 경주시 밖입니다",
        severity="warn",
    )


def building_checks(
    buildings: Sequence[BuildingRow],
    addresses: Collection[Key] | None,
    city: BaseGeometry | None,
    previous: Mapping[str, int] | None,
) -> list[QualityCheck]:
    if addresses is None:
        refer = skipped("buildings_refer", _NO_JUSO)
    else:
        refer = _none_left(
            "buildings_refer",
            [_key_text(row.key) for row in buildings if row.key not in addresses],
            "건물 좌표가 주소 목록에 있는 주소를 가리킴",
            "건물 좌표가 모두 주소를 가리킵니다.",
            "없는 주소를 가리키는 건물 좌표가 있습니다",
        )
    return [
        check_not_empty(len(buildings)),
        _unique(row.key for row in buildings),
        refer,
        _outside("buildings_inside", [(b.lon, b.lat) for b in buildings], city, "건물"),
        check_count_change({"buildings": len(buildings)}, previous),
    ]


def road_checks(
    lines: Sequence[RoadLine],
    houses: Sequence[HouseRow],
    road_names: Collection[str] | None,
    city: BaseGeometry | None,
    previous: Mapping[str, int] | None,
) -> list[QualityCheck]:
    if road_names is None:
        named = skipped("roads_named", _NO_JUSO)
    else:
        named = _none_left(
            "roads_named",
            sorted({line.name for line in lines if line.name not in road_names}),
            "도로 선의 이름이 주소 목록의 도로명임",
            "도로 선의 이름이 모두 주소 목록에 있습니다.",
            "주소 목록에 없는 도로 이름이 있습니다",
        )
    return [
        check_not_empty(len(lines)),
        named,
        _outside("houses_inside", [(h.lon, h.lat) for h in houses], city, "번지"),
        check_count_change({"roads": len(lines), "houses": len(houses)}, previous),
    ]

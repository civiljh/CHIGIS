"""현상변경 허용기준 구역(`khs_alteration_criteria`)의 품질 검사. 순수 함수다.

원본의 줄(`ZoneRow`)은 유산마다 같은 구역을 되풀이한다. 결과는 (묶음, 구역 이름)으로 하나만
남기므로, 묶음 안에서 유산마다 구역 목록이 같고 같은 구역의 도형이 서로 같아야 한다. 검사의
항목에는 묶음 번호나 유산 코드만 담는다(유산 이름은 번역 표에 없는 것이 있다).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final, TypedDict

import geopandas as gpd
import shapely
from pydantic import JsonValue

from chigis.catalog.quality import (
    QualityCheck,
    check_bounds,
    check_geometry_valid,
    make_check,
)

ZONE_NAME_RE: Final = re.compile(r"(?P<first>[1-5])(?:-(?P<sub>[1-9][0-9]*))?구역")
KEY_COLUMNS: Final = ("group_code", "zone_name", "geometry")
TEXT_COLUMNS: Final = ("name", "designation_name", "address")


@dataclass(frozen=True)
class ZoneRow:
    """원본의 한 줄. 글은 앞뒤 공백을 지운 것이고, 비면 None이다."""

    group_code: str | None
    name: str | None
    designation_name: str | None
    address: str | None
    zone_name: str | None
    geometry: Any


class GroupHeritage(TypedDict):
    name: str | None
    designation_name: str | None
    address: str | None
    heritage_code: str | None


class ZoneGroup(TypedDict):
    """`criteria_groups.json`의 묶음 하나."""

    group_code: str
    zone_ids: list[str]
    heritages: list[GroupHeritage]


def check_single_layer(layers: Sequence[str]) -> QualityCheck:
    count = len(layers)
    if count == 1:
        return make_check("single_layer", "pass", count, 1, "셰이프파일 층이 하나입니다.")
    message = f"셰이프파일 층이 {count}개입니다. 하나여야 합니다."
    return make_check("single_layer", "fail", count, 1, message)


def check_columns(missing: Sequence[str], rows: Sequence[ZoneRow]) -> QualityCheck:
    """`missing`은 원본에 없는 열(결과에서 쓰는 이름)이다."""
    expected = "필수 열이 모두 있고 빈 값이 없음"
    if missing:
        value: JsonValue = {"missing_columns": list(missing)}
        message = f"필수 열이 없습니다: {', '.join(missing)}"
        return make_check("required_fields", "fail", value, expected, message, missing)
    keyless = sum(
        1
        for row in rows
        if row.group_code is None
        or row.zone_name is None
        or row.geometry is None
        or row.geometry.is_empty
    )
    if keyless:
        message = f"묶음 번호, 구역 이름, 도형이 빈 줄이 {keyless}개 있습니다."
        return make_check("required_fields", "fail", keyless, expected, message)
    blank = sum(1 for row in rows if None in (row.name, row.designation_name, row.address))
    if blank:
        message = f"빈 값이 있습니다({blank}건)."
        return make_check("required_fields", "warn", blank, expected, message)
    message = "필수 열이 모두 있고 비어 있지 않습니다."
    return make_check("required_fields", "pass", 0, expected, message)


def _by_group(rows: Sequence[ZoneRow]) -> dict[str, list[ZoneRow]]:
    groups: dict[str, list[ZoneRow]] = {}
    for row in rows:
        groups.setdefault(str(row.group_code), []).append(row)
    return groups


def _is_consistent(rows: Sequence[ZoneRow]) -> bool:
    """묶음 하나: 유산마다 구역 목록이 같고, 같은 구역 이름의 도형이 모두 같다."""
    zones: dict[tuple[str | None, str | None, str | None], list[str]] = {}
    shapes: dict[str, set[bytes]] = {}
    for row in rows:
        heritage = (row.name, row.designation_name, row.address)
        zones.setdefault(heritage, []).append(str(row.zone_name))
        shapes.setdefault(str(row.zone_name), set()).add(shapely.to_wkb(row.geometry))
    lists = {tuple(sorted(names)) for names in zones.values()}
    return len(lists) == 1 and all(len(wkb) == 1 for wkb in shapes.values())


def check_group_consistency(rows: Sequence[ZoneRow]) -> QualityCheck:
    expected = "구역 목록과 도형이 모두 같음"
    bad = sorted(code for code, part in _by_group(rows).items() if not _is_consistent(part))
    if not bad:
        message = "묶음 안에서 유산마다 구역 목록이 같고, 같은 구역의 도형이 서로 같습니다."
        return make_check("group_consistency", "pass", 0, expected, message)
    message = f"유산마다 구역 목록이 다르거나 같은 구역의 도형이 다른 묶음이 {len(bad)}개 있습니다."
    return make_check("group_consistency", "fail", len(bad), expected, message, bad)


def unknown_zone_names(rows: Sequence[ZoneRow]) -> list[str]:
    names = {str(row.zone_name) for row in rows}
    return sorted(name for name in names if ZONE_NAME_RE.fullmatch(name) is None)


def check_zone_names(rows: Sequence[ZoneRow]) -> QualityCheck:
    expected = "1–5로 시작하는 구역 이름"
    bad = unknown_zone_names(rows)
    if not bad:
        return make_check("zone_name", "pass", 0, expected, "구역 이름이 모두 정해진 모양입니다.")
    message = f"정해진 모양이 아닌 구역 이름이 {len(bad)}개 있습니다."
    groups = sorted({str(row.group_code) for row in rows if str(row.zone_name) in bad})
    return make_check("zone_name", "fail", len(bad), expected, message, groups)


def check_zone_shapes(zones: gpd.GeoDataFrame) -> list[QualityCheck]:
    """(묶음, 구역)마다 하나씩 남긴 도형의 유효성과 범위. 항목에는 구역 번호를 적는다."""
    labelled = zones.assign(heritage_code=zones["zone_id"], source_layer="zones")
    return [check_geometry_valid(labelled), check_bounds(labelled)]


def check_heritage_codes(groups: Sequence[ZoneGroup]) -> QualityCheck:
    unmatched = [
        group["group_code"]
        for group in groups
        for heritage in group["heritages"]
        if heritage["heritage_code"] is None
    ]
    if not unmatched:
        return make_check("heritage_code", "pass", 0, 0, "모든 유산의 코드를 찾았습니다.")
    message = f"유산 코드를 하나로 정하지 못한 유산이 {len(unmatched)}건 있습니다."
    return make_check("heritage_code", "warn", len(unmatched), 0, message, sorted(set(unmatched)))


def check_boundary_coverage(missing: Sequence[str]) -> QualityCheck:
    """경계 자료에는 있는데 허용기준이 없는 유산. 고시되지 않았을 수 있어 경고가 아니다."""
    if not missing:
        message = "경계 자료의 유산이 모두 허용기준 구역에 있습니다."
        return make_check("boundary_criteria", "pass", 0, None, message)
    message = (
        f"경계 자료에 있지만 허용기준 구역이 없는 유산이 {len(missing)}건 있습니다. "
        "고시되지 않았을 수 있습니다."
    )
    return make_check("boundary_criteria", "pass", len(missing), None, message, sorted(missing))

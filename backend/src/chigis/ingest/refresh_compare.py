"""저장해 둔 자료와 새로 받은 자료를 견준다. 파일과 네트워크를 건드리지 않는 순수 함수다.

결과에는 유산의 코드·이름·지정 종류와 면적만 담고 좌표는 담지 않는다.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import geopandas as gpd
import shapely
from pydantic import BaseModel, ConfigDict
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon
from shapely.geometry.base import BaseGeometry

from chigis import region
from chigis.display import display_measure
from chigis.ingest.errors import InvalidDownloadError

# 속성을 만들 때와 같은 규칙(같은 코드는 가장 늦은 갱신 시각)으로 목록의 갱신 시각을 고른다.
from chigis.ingest.khs_attributes import ListItem, ListPage, _latest_by_code

# 두 도형이 겹치지 않는 면적이 이 값을 넘으면 모양이 바뀐 것으로 본다.
SHAPE_TOLERANCE_M2: Final = 1.0
_POLYGONS: Final = frozenset({"Polygon", "MultiPolygon"})

ZoneKey = tuple[str, str]
"""(유산 코드, 구역 종류). 지정구역과 보호구역은 같은 코드를 쓴다."""


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ZoneRef(_Model):
    heritage_code: str
    zone_kind: str
    name: str | None
    designation_name: str | None


class ShapeChange(_Model):
    heritage_code: str
    zone_kind: str
    name: str | None
    previous_area_m2: float
    current_area_m2: float
    difference_area_m2: float
    """두 도형의 대칭차 면적(겹치지 않는 면적)."""


class NameChange(_Model):
    heritage_code: str
    zone_kind: str
    previous_name: str | None
    current_name: str | None
    previous_designation_name: str | None
    current_designation_name: str | None
    previous_designation_code: str | None
    current_designation_code: str | None


class BoundaryDiff(_Model):
    previous_count: int
    current_count: int
    added: list[ZoneRef]
    removed: list[ZoneRef]
    reshaped: list[ShapeChange]
    renamed: list[NameChange]

    @property
    def changed(self) -> bool:
        return bool(self.added or self.removed or self.reshaped or self.renamed)


class HeritageRef(_Model):
    heritage_code: str
    name: str | None


class UpdatedItem(_Model):
    heritage_code: str
    name: str | None
    previous_updated_at: str | None
    current_updated_at: str | None


class ListDiff(_Model):
    used_count: int
    previous_city_count: int
    current_city_count: int
    updated: list[UpdatedItem]
    missing: list[HeritageRef]
    new_city_items: list[HeritageRef]

    @property
    def changed(self) -> bool:
        return bool(self.updated or self.missing or self.new_city_items)


# --- 경계 --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Zone:
    name: str | None
    designation_code: str | None
    designation_name: str | None
    shapes: tuple[BaseGeometry | None, ...]


def _text(value: object) -> str | None:
    """빈 값(None, NaN, 공백)은 None. 그 밖에는 앞뒤 공백을 뗀 글자."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return str(value).strip() or None


def _joined(rows: Sequence[Mapping[str, Any]], column: str) -> str | None:
    values = {text for row in rows if (text := _text(row.get(column))) is not None}
    return ", ".join(sorted(values)) or None


def _zones(frame: gpd.GeoDataFrame) -> dict[ZoneKey, _Zone]:
    """구역마다 한 항목. 같은 코드가 한 구역 종류에 두 번 있으면(품질 경고) 함께 묶는다."""
    grouped: dict[ZoneKey, list[Mapping[str, Any]]] = {}
    for row in frame.to_dict("records"):
        key = (str(row["heritage_code"]), str(row["zone_kind"]))
        grouped.setdefault(key, []).append(row)
    return {
        key: _Zone(
            name=_joined(rows, "name"),
            designation_code=_joined(rows, "designation_code"),
            designation_name=_joined(rows, "designation_name"),
            shapes=tuple(row["geometry"] for row in rows),
        )
        for key, rows in grouped.items()
    }


def _surface(shapes: Sequence[BaseGeometry | None]) -> BaseGeometry:
    """도형들의 면 부분을 합친 것. 없으면 면적 0인 빈 도형. 잘못된 도형은 비교할 때만 고친다."""
    parts: list[BaseGeometry] = []
    for shape in shapes:
        if shape is None or shape.is_empty:
            continue
        valid = shape if shape.is_valid else shapely.make_valid(shape)
        parts.extend(part for part in shapely.get_parts(valid) if part.geom_type in _POLYGONS)
    if not parts:
        return MultiPolygon()
    return parts[0] if len(parts) == 1 else shapely.union_all(parts)


def _encoded(shapes: Sequence[BaseGeometry | None]) -> list[bytes | None]:
    return [None if shape is None else shape.wkb for shape in shapes]


def _shape_change(key: ZoneKey, before: _Zone, after: _Zone) -> ShapeChange | None:
    if _encoded(before.shapes) == _encoded(after.shapes):
        return None
    try:
        old, new = _surface(before.shapes), _surface(after.shapes)
        difference = old.symmetric_difference(new).area
    except GEOSException:
        # GEOS의 오류 문구에는 좌표가 들어 있을 수 있어 옮기지 않는다.
        raise InvalidDownloadError(f"경계 도형을 비교할 수 없습니다({key[0]}).") from None
    if not difference > SHAPE_TOLERANCE_M2:
        return None
    return ShapeChange(
        heritage_code=key[0],
        zone_kind=key[1],
        name=after.name,
        previous_area_m2=display_measure(old.area),
        current_area_m2=display_measure(new.area),
        difference_area_m2=display_measure(difference),
    )


def _name_change(key: ZoneKey, before: _Zone, after: _Zone) -> NameChange | None:
    old = (before.name, before.designation_name, before.designation_code)
    new = (after.name, after.designation_name, after.designation_code)
    if old == new:
        return None
    return NameChange(
        heritage_code=key[0],
        zone_kind=key[1],
        previous_name=before.name,
        current_name=after.name,
        previous_designation_name=before.designation_name,
        current_designation_name=after.designation_name,
        previous_designation_code=before.designation_code,
        current_designation_code=after.designation_code,
    )


def _refs(keys: Sequence[ZoneKey], zones: Mapping[ZoneKey, _Zone]) -> list[ZoneRef]:
    return [
        ZoneRef(
            heritage_code=key[0],
            zone_kind=key[1],
            name=zones[key].name,
            designation_name=zones[key].designation_name,
        )
        for key in keys
    ]


def compare_boundaries(previous: gpd.GeoDataFrame, current: gpd.GeoDataFrame) -> BoundaryDiff:
    """`read_boundary_zip`이 만든 두 표(EPSG:5179)를 구역(유산 코드 + 종류)별로 견준다."""
    before, after = _zones(previous), _zones(current)
    kept = sorted(before.keys() & after.keys())
    return BoundaryDiff(
        previous_count=len(previous),
        current_count=len(current),
        added=_refs(sorted(after.keys() - before.keys()), after),
        removed=_refs(sorted(before.keys() - after.keys()), before),
        reshaped=[s for key in kept if (s := _shape_change(key, before[key], after[key]))],
        renamed=[n for key in kept if (n := _name_change(key, before[key], after[key]))],
    )


# --- 목록 --------------------------------------------------------------------------------------


def _items(pages: Sequence[ListPage]) -> list[ListItem]:
    return [item for page in pages for item in page.items]


def _city_codes(items: Sequence[ListItem]) -> set[str]:
    name = region.current().names.ko
    return {item.code for item in items if item.city == name}


def compare_lists(
    used: Mapping[str, str | None],
    previous: Sequence[ListPage],
    current: Sequence[ListPage],
    names: Mapping[str, str | None],
) -> ListDiff:
    """쓰는 유산의 갱신 시각·존재 여부와, 지난 목록에 없던 도시의 항목을 찾는다.

    `used`는 분석에 쓰는 유산의 코드 → 이름, `names`는 새 목록의 코드 → 이름이다. 갱신 시각은
    저장해 둔 목록과 새 목록을 견준다. attributes.json의 값은 그 도시 항목에서만 채워지므로, 다른
    시 이름으로 적힌 유산은 다시 받아도 늘 '바뀜'이 되기 때문이다. 같은 이유로 '없음'도 목록
    전체에서 찾는다.
    """
    before, after = _items(previous), _items(current)
    stored, latest = _latest_by_code(before), _latest_by_code(after)
    updated: list[UpdatedItem] = []
    missing: list[HeritageRef] = []
    for code, name in sorted(used.items()):
        old, new = stored.get(code), latest.get(code)
        if new is None:
            if old is not None:
                missing.append(HeritageRef(heritage_code=code, name=name))
        elif old is None or old.registered_at != new.registered_at:
            updated.append(
                UpdatedItem(
                    heritage_code=code,
                    name=name,
                    previous_updated_at=None if old is None else old.registered_at,
                    current_updated_at=new.registered_at,
                )
            )
    old_city, new_city = _city_codes(before), _city_codes(after)
    return ListDiff(
        used_count=len(used),
        previous_city_count=len(old_city),
        current_city_count=len(new_city),
        updated=updated,
        missing=missing,
        new_city_items=[
            HeritageRef(heritage_code=code, name=names.get(code))
            for code in sorted(new_city - old_city)
        ],
    )

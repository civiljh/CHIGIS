"""지정·보호구역 도형의 공간 관계. 좌표계는 EPSG:5179이고 거리와 넓이의 단위는 m, ㎡다.

유산마다 지정구역을 합친 D, 보호구역을 합친 P, 둘을 합친 U를 둔다.

- `overlap`: U끼리 겹친 넓이가 `AREA_NOISE_M2` 이상. 값은 겹친 넓이다.
- `inside`: D가 다른 D 안에 있음(a가 b 안). 서로 안이면(같은 도형) `same`.
- `near`: 겹치지 않고 U끼리 500m 안. 값은 거리이며 닿기만 한 것은 0이다.

`sql/`의 질의가 같은 규칙으로 계산한다. 이 파일을 바꾸면 그 질의도 함께 바꾼다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import shapely
from shapely.geometry.base import BaseGeometry

from chigis.zone.geometry import AREA_NOISE_M2

NEAR_DISTANCE_M: Final = 500.0
# PostGIS와 Shapely의 값이 이보다 많이 다르면 결과를 내보내지 않는다.
TOLERANCE: Final = 0.01

RelationKind = Literal["overlap", "inside", "same", "near"]


@dataclass(frozen=True)
class SiteShape:
    """유산 하나의 도형 D, P, U."""

    code: str
    designated: BaseGeometry | None
    protection: BaseGeometry | None
    union: BaseGeometry


@dataclass(frozen=True)
class Relation:
    a: str
    b: str
    kind: RelationKind
    value: float | None  # overlap은 겹친 넓이, near는 거리, inside와 same은 없음


def relation_key(relation: Relation) -> tuple[str, str, str]:
    return relation.a, relation.b, relation.kind


def merged(geometries: Sequence[BaseGeometry]) -> BaseGeometry | None:
    """하나면 그대로(점 순서를 바꾸지 않는다), 여럿이면 합친 도형, 없으면 None."""
    if not geometries:
        return None
    return geometries[0] if len(geometries) == 1 else shapely.union_all(geometries)


def site_shape(
    code: str, designated: Sequence[BaseGeometry], protection: Sequence[BaseGeometry]
) -> SiteShape:
    inner, outer = merged(designated), merged(protection)
    union = merged([g for g in (inner, outer) if g is not None])
    if union is None:
        raise ValueError(f"{code}의 지정·보호구역 도형이 없습니다.")
    return SiteShape(code, inner, outer, union)


def _contained(inner: BaseGeometry, outer: BaseGeometry) -> bool:
    # 넓이가 잡음만 한 도형은 닿기만 해도 "안에 있음"이 되므로 뺀다.
    return bool(
        shapely.area(inner) > AREA_NOISE_M2
        and shapely.area(shapely.difference(inner, outer)) <= AREA_NOISE_M2
    )


def _inside(a: SiteShape, b: SiteShape) -> list[Relation]:
    x, y = a.designated, b.designated
    if x is None or y is None or not shapely.intersects(x, y):
        return []
    x_in_y, y_in_x = _contained(x, y), _contained(y, x)
    if x_in_y and y_in_x:
        return [Relation(a.code, b.code, "same", None)]
    if x_in_y:
        return [Relation(a.code, b.code, "inside", None)]
    if y_in_x:
        return [Relation(b.code, a.code, "inside", None)]
    return []


def _pair(a: SiteShape, b: SiteShape) -> list[Relation]:
    """`a.code < b.code`인 두 유산의 관계."""
    found: list[Relation] = []
    shared = 0.0
    if shapely.intersects(a.union, b.union):
        shared = float(shapely.area(shapely.intersection(a.union, b.union)))
    if shared >= AREA_NOISE_M2:
        found.append(Relation(a.code, b.code, "overlap", shared))
    else:
        distance = float(shapely.distance(a.union, b.union))
        if distance <= NEAR_DISTANCE_M:
            found.append(Relation(a.code, b.code, "near", distance))
    return found + _inside(a, b)


def shapely_relations(shapes: Sequence[SiteShape]) -> list[Relation]:
    """모든 유산 쌍의 관계. (a, b, 종류) 순서다."""
    ordered = sorted(shapes, key=lambda s: s.code)
    if not ordered:
        return []
    unions = np.array([s.union for s in ordered], dtype=object)
    first, second = shapely.STRtree(unions).query(
        unions, predicate="dwithin", distance=NEAR_DISTANCE_M
    )
    pairs = sorted((int(i), int(j)) for i, j in zip(first, second, strict=True) if i < j)
    found = [relation for i, j in pairs for relation in _pair(ordered[i], ordered[j])]
    return sorted(found, key=relation_key)


def _sample(keys: list[tuple[str, str, str]]) -> str:
    return "" if not keys else f"(예: {' '.join(keys[0])})"


def first_difference(expected: Sequence[Relation], actual: Sequence[Relation]) -> str | None:
    """Shapely(`expected`)와 PostGIS(`actual`)의 결과가 다른 곳. 같으면 None."""
    left = {relation_key(r): r.value for r in expected}
    right = {relation_key(r): r.value for r in actual}
    only_left = sorted(left.keys() - right.keys())
    only_right = sorted(right.keys() - left.keys())
    if only_left or only_right:
        return (
            f"관계의 목록이 다릅니다. Shapely에만 {len(only_left)}건{_sample(only_left)}, "
            f"PostGIS에만 {len(only_right)}건{_sample(only_right)}."
        )
    for key in sorted(left):
        mine, theirs = left[key], right[key]
        if mine is None and theirs is None:
            continue
        if mine is None or theirs is None or abs(mine - theirs) > TOLERANCE:
            return f"{' '.join(key)}의 값이 다릅니다. Shapely {mine}, PostGIS {theirs}."
    return None

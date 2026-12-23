"""지정·보호구역과 구역의 관계 (ADR-0006, docs/API.md 6장).

- 거리는 지정구역과 보호구역을 합친 모양에서 잰다. 합친 모양까지의 거리는 각 도형까지 거리의
  최솟값과 같으므로 도형을 합치는 계산은 하지 않는다.
- 표시하면 0.0㎡가 되는 겹침은 닿기만 한 것으로 본다.
"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import Polygon

from chigis.display import display_measure
from chigis.zone.context import HeritageTable
from chigis.zone.geometry import AREA_NOISE_M2
from chigis.zone.models import HeritageDistance, HeritageOverlap, HeritageSummary, ZoneKind

_KINDS: Final[tuple[ZoneKind, ...]] = ("designated", "protection")


@dataclass(frozen=True)
class SiteRef:
    """유산 하나(코드 단위)와 구역에서의 거리(반올림하기 전)."""

    code: str
    name: str
    designation: str
    distance_m: float


@dataclass(frozen=True)
class HeritageResult:
    """응답에 싣는 목록과, 확인 사항·의견·경고가 쓰는 유산 목록."""

    summary: HeritageSummary
    sites: tuple[SiteRef, ...]  # 모든 유산, 가까운 순(같으면 코드 순)
    overlapping: tuple[SiteRef, ...]  # 겹치는 유산, 겹친 면적이 넓은 순(같으면 코드 순)

    @property
    def nearest_distance_m(self) -> float | None:
        return self.sites[0].distance_m if self.sites else None


@dataclass
class _Part:
    """유산 하나의 지정구역 또는 보호구역. 같은 종류의 행이 여러 개면 합친다."""

    row: int
    distance: float
    area: float


def _overlap_areas(
    geometries: NDArray[np.object_], zone: Polygon, distances: NDArray[np.float64]
) -> NDArray[np.float64]:
    areas = np.zeros(distances.size)
    touching = np.flatnonzero(distances == 0.0)
    if touching.size:
        areas[touching] = shapely.area(shapely.intersection(geometries[touching], zone))
    areas[areas < AREA_NOISE_M2] = 0.0
    return areas


def _group(
    table: HeritageTable, distances: NDArray[np.float64], areas: NDArray[np.float64]
) -> dict[str, dict[ZoneKind, _Part]]:
    by_code: dict[str, dict[ZoneKind, _Part]] = {}
    for row, (code, kind) in enumerate(zip(table.code, table.zone_kind, strict=True)):
        parts = by_code.setdefault(code, {})
        distance, area = float(distances[row]), float(areas[row])
        part = parts.get(kind)
        if part is None:
            parts[kind] = _Part(row, distance, area)
        else:
            part.distance = min(part.distance, distance)
            part.area += area
    return by_code


def _closer_kind(parts: dict[ZoneKind, _Part]) -> ZoneKind:
    """가까운 쪽. 거리가 같으면 지정구역."""
    return min(parts, key=lambda kind: (parts[kind].distance, _KINDS.index(kind)))


def _overlap_entry(table: HeritageTable, part: _Part, kind: ZoneKind) -> HeritageOverlap:
    row = part.row
    return HeritageOverlap(
        code=table.code[row],
        name=table.name[row],
        designation=table.designation[row],
        zone=kind,
        type=table.type[row],
        era=table.era[row],
        overlap_area_m2=display_measure(part.area),
    )


def _distance_entry(table: HeritageTable, part: _Part, kind: ZoneKind) -> HeritageDistance:
    row = part.row
    return HeritageDistance(
        code=table.code[row],
        name=table.name[row],
        designation=table.designation[row],
        zone=kind,
        type=table.type[row],
        era=table.era[row],
        distance_m=display_measure(part.distance),
    )


def analyze_heritage(table: HeritageTable, zone: Polygon, *, buffer_m: int) -> HeritageResult:
    """겹치는 지정·보호구역, `buffer_m` 안의 유산, 가장 가까운 유산."""
    if not table.code:
        empty = HeritageSummary(overlaps=[], nearby=[], nearest=None)
        return HeritageResult(summary=empty, sites=(), overlapping=())

    distances = shapely.distance(table.geometry, zone)
    areas = _overlap_areas(table.geometry, zone, distances)
    by_code = _group(table, distances, areas)

    closest = {code: _closer_kind(parts) for code, parts in by_code.items()}
    distance_of = {code: by_code[code][closest[code]].distance for code in by_code}
    overlap_of = {code: sum(p.area for p in parts.values()) for code, parts in by_code.items()}

    def ref(code: str) -> SiteRef:
        part = by_code[code][closest[code]]
        return SiteRef(
            code=code,
            name=table.name[part.row],
            designation=table.designation[part.row],
            distance_m=distance_of[code],
        )

    order = sorted(by_code, key=lambda code: (distance_of[code], code))
    overlapped = sorted(
        (code for code in by_code if overlap_of[code] > 0),
        key=lambda code: (-overlap_of[code], code),
    )
    # 같은 유산의 지정구역과 보호구역은 이어서 적는다.
    entries = [
        (by_code[code][kind], kind)
        for code in overlapped
        for kind in _KINDS
        if kind in by_code[code] and by_code[code][kind].area > 0
    ]
    nearest = min(by_code, key=lambda code: (distance_of[code], -overlap_of[code], code))

    summary = HeritageSummary(
        overlaps=[_overlap_entry(table, part, kind) for part, kind in entries],
        nearby=[
            _distance_entry(table, by_code[code][closest[code]], closest[code])
            for code in order
            if overlap_of[code] == 0 and distance_of[code] <= buffer_m
        ],
        nearest=_distance_entry(table, by_code[nearest][closest[nearest]], closest[nearest]),
    )
    return HeritageResult(
        summary=summary,
        sites=tuple(ref(code) for code in order),
        overlapping=tuple(ref(code) for code in overlapped),
    )

"""격자 하나와 지정·보호구역의 관계 (docs/API.md 4장).

- 겹치는 구역은 격자 정사각형으로, 가장 가까운 구역은 격자 중심으로 찾는다(안이면 거리 0).
- 거리와 면적은 EPSG:5179의 반올림하기 전 값이다. 지도 표시 규칙은 호출하는 쪽이 적용한다.
- 동률 규칙은 구역 분석(`chigis.zone.heritage`)과 같다: 겹친 면적이 넓은 유산, 코드 순. 한
  유산의 지정구역과 보호구역이 똑같이 가까우면 지정구역이다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import Point, Polygon

from chigis.zone.context import HeritageTable
from chigis.zone.geometry import AREA_NOISE_M2
from chigis.zone.models import HeritageTypeKey, ZoneKind

_KINDS: Final[tuple[ZoneKind, ...]] = ("designated", "protection")


@dataclass(frozen=True)
class HeritageMatch:
    code: str
    name: str
    designation: str
    zone: ZoneKind
    type: HeritageTypeKey | None
    era: str | None


@dataclass(frozen=True)
class NearestHeritage:
    match: HeritageMatch
    distance_m: float


@dataclass(frozen=True)
class CellHeritage:
    overlaps: tuple[HeritageMatch, ...]  # 겹친 면적이 넓은 유산부터
    nearest: NearestHeritage | None  # 구역이 하나도 없으면 None


class HeritageIndex:
    """지정·보호구역의 공간 색인. 만들 때 한 번 계산하고 여러 요청이 함께 읽는다."""

    def __init__(self, table: HeritageTable) -> None:
        self._table = table
        self._tree = STRtree(table.geometry) if table.code else None
        if self._tree is not None:
            # 색인은 처음 질의할 때 만들어지므로, 여러 스레드가 함께 쓰기 전에 만든다.
            self._tree.query(Point(0.0, 0.0))

    def _match(self, row: int) -> HeritageMatch:
        table = self._table
        return HeritageMatch(
            code=table.code[row],
            name=table.name[row],
            designation=table.designation[row],
            zone=table.zone_kind[row],
            type=table.type[row],
            era=table.era[row],
        )

    def _overlap_areas(
        self, tree: STRtree, cell: Polygon
    ) -> dict[str, dict[ZoneKind, tuple[int, float]]]:
        """겹친 면적이 있는 도형을 유산과 구역 종류로 묶는다. 값은 (첫 행, 면적의 합)."""
        table = self._table
        grouped: dict[str, dict[ZoneKind, tuple[int, float]]] = {}
        rows = np.sort(tree.query(cell, predicate="intersects"))
        areas = shapely.area(shapely.intersection(table.geometry[rows], cell))
        for row, area in zip(rows.tolist(), areas.tolist(), strict=True):
            if area < AREA_NOISE_M2:
                continue
            parts = grouped.setdefault(table.code[row], {})
            first, total = parts.get(table.zone_kind[row], (row, 0.0))
            parts[table.zone_kind[row]] = (first, total + area)
        return grouped

    def _nearest(
        self, tree: STRtree, center: Point, overlap_of: dict[str, float]
    ) -> NearestHeritage:
        rows, distances = tree.query_nearest(center, return_distance=True, all_matches=True)
        table = self._table
        best_rows: Sequence[int] = rows.tolist()
        code = min(
            {table.code[row] for row in best_rows},
            key=lambda item: (-overlap_of.get(item, 0.0), item),
        )
        row = min(
            (row for row in best_rows if table.code[row] == code),
            key=lambda item: (_KINDS.index(table.zone_kind[item]), item),
        )
        return NearestHeritage(match=self._match(row), distance_m=float(distances.min()))

    def around(self, cell: Polygon, center: Point) -> CellHeritage:
        tree = self._tree
        if tree is None:
            return CellHeritage(overlaps=(), nearest=None)
        grouped = self._overlap_areas(tree, cell)
        overlap_of = {
            code: sum(area for _, area in parts.values()) for code, parts in grouped.items()
        }
        ordered = sorted(grouped, key=lambda code: (-overlap_of[code], code))
        overlaps = tuple(
            self._match(grouped[code][kind][0])
            for code in ordered
            for kind in _KINDS
            if kind in grouped[code]
        )
        return CellHeritage(overlaps=overlaps, nearest=self._nearest(tree, center, overlap_of))

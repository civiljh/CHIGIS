"""모든 주소의 자리를 어림한다. 순수 계산이며 좌표는 EPSG:5179(m)다(ADR-0013 결정 3).

1. 믿을 만한 자리(가게가 있는 건물과 확실한 어림)를 모은다. 지번 이웃과 도로의 방향에 쓴다.
2. 자리를 아는 주소를 '모르는 주소의 처지'로 숨기고 같은 방법으로 찾아 예상 오차표를 만든다.
3. 모르는 주소마다 후보를 만들고 예상 오차가 가장 작은 것을 고른다.

기준 구현과 같은 결과를 내려면 주소·건물·도로의 차례와 난수의 쓰임을 바꾸지 않는다.
"""

import re
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry.base import BaseGeometry

from chigis.address.calibration import (
    BandResult,
    Cell,
    error_table,
    expected_error,
    hidden_bands,
)
from chigis.address.lot_neighbors import LotId, LotNeighbours
from chigis.address.numbering import NO_KNOWN, Along, Known, Line, along
from chigis.address.records import AddressRow, BuildingRow, Key, Names, RoadLine
from chigis.address.roads import FloatArray, Road, join_road
from chigis.address.settings import (
    AGREE_FAIR,
    AGREE_STRONG,
    DRAWS,
    EVIDENCE_LOT_GAP,
    EVIDENCE_MIN,
    EVIDENCE_SCATTER_M,
    LOT_EDGES,
    NEAR_SUB,
    NUMBER_M,
    REACH_M,
    SEED,
    SHAPE_OVER_M,
    SPREAD_LIMIT_M,
    SPREAD_M,
    START_NEAR_M,
    SUB_EDGES,
    TOWN_FAR_M,
    TOWN_MIN,
    TRUSTED_SAME_M,
    TRUSTED_SHAPE_M,
    TRUSTED_SUB,
)
from chigis.geo.crs import lonlat_to_analysis_array

# "○○로181번길"은 큰 도로의 181번 자리에서 갈라진다.
_SIDE_ROAD = re.compile(r"(.+?(?:로|길))(\d+)번(?:안)?길")
NO_METHOD = "none"


@dataclass(frozen=True, eq=False)
class LocateInput:
    addresses: Sequence[AddressRow]
    """키 순서(도로명코드·지하·본번·부번)."""
    buildings: Sequence[BuildingRow]
    """키 순서."""
    names: Names
    road_lines: Sequence[RoadLine]
    city: BaseGeometry
    """EPSG:5179의 시 경계. 밖의 후보는 쓰지 않는다."""


class Estimate(NamedTuple):
    expected: float
    """숨긴 시험에서 잰 90% 오차. 후보가 없으면 무한대."""
    method: str
    """`same`, `shape`, `shape0`, `between`, `beyond`, `lot`, `none`."""
    xy: FloatArray | None


@dataclass(frozen=True, eq=False)
class LocateResult:
    building_xy: dict[Key, FloatArray]
    """가게 좌표가 있는 주소의 자리."""
    estimates: dict[Key, Estimate]
    """나머지 주소의 어림. 키 순서."""
    table: dict[Cell, float]
    trials: int
    bands: list[BandResult]


class _Candidate(NamedTuple):
    cell: Cell
    xy: FloatArray


def _cut(value: float, edges: Sequence[float]) -> int:
    return int(np.searchsorted(edges, value, side="right"))


def _to_xy(lon: Sequence[float], lat: Sequence[float]) -> FloatArray:
    east, north = lonlat_to_analysis_array(np.asarray(lon, float), np.asarray(lat, float))
    return np.column_stack((east, north))


class _Locator:
    """한 번의 계산에 쓰는 색인과 중간 결과."""

    def __init__(self, data: LocateInput) -> None:
        self.city = data.city
        shapely.prepare(self.city)
        self.names = data.names
        self.lot_of = {
            a.key: LotId(a.town_code, a.mountain, a.lot_main, a.lot_sub) for a in data.addresses
        }
        self.keys = [b.key for b in data.buildings]
        self.xy = _to_xy([b.lon for b in data.buildings], [b.lat for b in data.buildings])
        have = set(self.keys)
        self.unknown = [key for key in self.lot_of if key not in have]
        self.town_trees = self._town_trees()
        self.roads = self._roads(data.road_lines)
        self.buildings_of = self._group(self.keys)
        self.addresses_of: dict[str, list[Key]] = defaultdict(list)
        for key in self.lot_of:
            self.addresses_of[key.road_code].append(key)
        self.known = {code: self._known(rows) for code, rows in self.buildings_of.items()}
        self.start = self._starts()
        self.full_lines = {
            code: Line(road, self.known[code], self.start[code])
            for code, road in self.roads.items()
            if code in self.known
        }

    # --- 색인 --------------------------------------------------------------------------------

    @staticmethod
    def _group(keys: Sequence[Key]) -> dict[str, list[int]]:
        groups: dict[str, list[int]] = defaultdict(list)
        for number, key in enumerate(keys):
            groups[key.road_code].append(number)
        return groups

    def _town_trees(self) -> dict[str, tuple[cKDTree, list[int]]]:
        groups: dict[str, list[int]] = defaultdict(list)
        for number, key in enumerate(self.keys):
            groups[self.lot_of[key].town_code].append(number)
        return {town: (cKDTree(self.xy[rows]), rows) for town, rows in groups.items()}

    def _roads(self, lines: Sequence[RoadLine]) -> dict[str, Road]:
        code_of = {name: code for code, name in self.names.roads.items()}
        ways: dict[str, list[FloatArray]] = defaultdict(list)
        for line in lines:
            lon, lat = zip(*line.coords, strict=True)
            ways[code_of[line.name]].append(_to_xy(lon, lat))
        joined = ((code, join_road(ways[code])) for code in sorted(ways))
        return {code: road for code, road in joined if road is not None}

    def _known(self, rows: list[int]) -> Known:
        main = np.array([self.keys[i].main for i in rows], float)
        sub = np.array([self.keys[i].sub for i in rows], float)
        return Known(main, sub, self.xy[rows])

    def _known_on(self, code: str) -> Known:
        return self.known.get(code, NO_KNOWN)

    def _starts(self) -> dict[str, FloatArray | None]:
        code_of = {name: code for code, name in self.names.roads.items()}
        return {code: self._start_of(name, code_of) for code, name in self.names.roads.items()}

    def _start_of(self, name: str, code_of: Mapping[str, str]) -> FloatArray | None:
        """갈라지는 자리: 큰 도로의 그 번호 자리(아는 번호가 있어야 한다)."""
        match = _SIDE_ROAD.fullmatch(name)
        parent = code_of.get(match[1]) if match else None
        if match is None or parent is None:
            return None
        known = self._known_on(parent)
        line = Line(self.roads[parent], known) if parent in self.roads else None
        found = along(int(match[2]), 0, known, line)
        return found.xy if found is not None and found.how != "shape0" else None

    # --- 후보 --------------------------------------------------------------------------------

    def _in_town(self, key: Key, xy: FloatArray, me: int) -> bool:
        """적힌 동·리의 아는 건물에서 너무 멀지 않은지. `me`는 숨긴 건물의 차례(없으면 -1)."""
        tree, rows = self.town_trees.get(self.lot_of[key].town_code, (None, []))
        if tree is None or len(rows) - (me in rows) < TOWN_MIN:
            return True
        distance, index = tree.query(xy, k=2)
        nearest = distance[1] if rows[index[0]] == me else distance[0]
        return bool(float(nearest) <= TOWN_FAR_M)

    def _candidates(
        self,
        key: Key,
        known: Known,
        line: Line | None,
        evidence: str | None,
        lots: LotNeighbours,
        hidden_road: str | None,
        me: int = -1,
    ) -> list[_Candidate]:
        found: list[_Candidate] = []
        place = along(key.main, key.sub, known, line)
        if place is not None:
            found.append(_Candidate(_along_cell(place, key.sub, line, evidence), place.xy))
        near = lots.near(self.lot_of[key], hidden_road)
        if near is not None:
            cell = ("lot", _cut(near.scatter, SPREAD_M), _cut(near.gap, LOT_EDGES))
            found.append(_Candidate(cell, near.xy))
        return [
            candidate
            for candidate in found
            if shapely.contains_xy(self.city, *candidate.xy)
            and self._in_town(key, candidate.xy, me)
        ]

    # --- 1단계 -------------------------------------------------------------------------------

    def trusted(self) -> tuple[dict[Key, FloatArray], FloatArray]:
        """(믿을 만한 자리: 건물 먼저 그다음 모르는 주소 차례, 모르는 주소마다 아는 번호까지 m)."""
        positions = {key: self.xy[i] for i, key in enumerate(self.keys)}
        reach = np.full(len(self.unknown), np.nan)
        for number, key in enumerate(self.unknown):
            line = self.full_lines.get(key.road_code)
            place = along(key.main, key.sub, self._known_on(key.road_code), line)
            if place is None:
                continue
            reach[number] = place.reach
            if _is_trusted(key, place, line):
                positions[key] = place.xy
        return positions, reach

    # --- 도로의 방향 -------------------------------------------------------------------------

    def direction(self, code: str, lots: LotNeighbours, hide: bool) -> tuple[Line, str]:
        """아는 번호가 없는 도로의 방향과 그 근거. `hide`면 이 도로의 자리는 보지 않는다."""
        road = self.roads[code]
        start = self.start[code]
        if start is not None:
            head = np.hypot(*(road.at(0.0) - start))
            tail = np.hypot(*(road.at(road.length) - start))
            evidence = "start" if min(head, tail) <= START_NEAR_M else "start-far"
            return Line(road, up=bool(head <= tail)), evidence
        return self._by_lots(road, code, lots, hide)

    def _by_lots(self, road: Road, code: str, lots: LotNeighbours, hide: bool) -> tuple[Line, str]:
        """지번이 가까운 곳의 자리와 잘 맞는 쪽. 근거가 모자라면 서남 → 동북."""
        seen: list[tuple[int, FloatArray]] = []
        for key in self.addresses_of[code]:
            if key.sub > TRUSTED_SUB:
                continue
            near = lots.near(self.lot_of[key], key.road_code if hide else None)
            if near and near.gap <= EVIDENCE_LOT_GAP and near.scatter <= EVIDENCE_SCATTER_M:
                seen.append((key.main, near.xy))
        if len(seen) < EVIDENCE_MIN:
            return Line(road), "rule"
        forward, backward = (
            np.array([np.hypot(*(line.at(main)[0] - xy)) for main, xy in seen])
            for line in (Line(road, up=True), Line(road, up=False))
        )
        agreement = float(np.mean(forward < backward))
        label = _agreement_label(max(agreement, 1 - agreement))
        return Line(road, up=bool(np.median(forward) < np.median(backward))), label

    # --- 2단계 -------------------------------------------------------------------------------

    def hidden_trials(
        self,
        reach: FloatArray,
        lots: LotNeighbours,
        directions: Mapping[str, tuple[Line, str]],
    ) -> list[tuple[int, list[tuple[Cell, float]]]]:
        """아는 주소마다 `DRAWS`번, 모르는 주소 하나의 처지만큼 둘레를 숨기고 찾는다.

        (건물의 차례, [(칸, 실제 거리)])의 목록이다. 처지는 아는 번호까지의 거리이며 `reach`에서
        고정한 씨앗으로 뽑는다.
        """
        random = np.random.default_rng(SEED)
        trials: list[tuple[int, list[tuple[Cell, float]]]] = []
        if not len(reach):
            return trials
        for me, (key, xy) in enumerate(zip(self.keys, self.xy, strict=True)):
            known = self.known[key.road_code]
            others = np.array(self.buildings_of[key.road_code]) != me
            apart = np.where(
                known.main == key.main,
                np.abs(known.sub - key.sub),
                np.abs(known.main - key.main),
            )
            for distance in reach[random.integers(len(reach), size=DRAWS)]:
                visible = self._visible(others, apart * NUMBER_M, distance)
                trials.append((me, self._trial(me, key, xy, known.only(visible), lots, directions)))
        return trials

    @staticmethod
    def _visible(others: np.ndarray, apart: FloatArray, distance: float) -> np.ndarray:
        """아는 채로 둘 곳. 처지가 무한대(또는 없음)면 모두 숨긴다."""
        if not np.isfinite(distance):
            return np.zeros(len(others), bool)
        return others & (apart >= distance)

    def _trial(
        self,
        me: int,
        key: Key,
        xy: FloatArray,
        known: Known,
        lots: LotNeighbours,
        directions: Mapping[str, tuple[Line, str]],
    ) -> list[tuple[Cell, float]]:
        code = key.road_code
        line, evidence = None, None
        if code in self.roads and len(known):
            line = Line(self.roads[code], known, self.start[code])
        if code in self.roads and (line is None or not line.has_known):
            line, evidence = directions[code]
        candidates = self._candidates(key, known, line, evidence, lots, code, me)
        return [(c.cell, float(np.hypot(*(c.xy - xy)))) for c in candidates]

    # --- 3단계 -------------------------------------------------------------------------------

    def estimate(
        self,
        key: Key,
        table: Mapping[Cell, float],
        lots: LotNeighbours,
        directions: Mapping[str, tuple[Line, str]],
    ) -> Estimate:
        code = key.road_code
        line, evidence = self.full_lines.get(code), None
        if code in self.roads and (line is None or not line.has_known):
            line, evidence = directions[code]
        candidates = self._candidates(key, self._known_on(code), line, evidence, lots, None)
        ranked = [(expected_error(table, c.cell), c) for c in candidates]
        best = min(ranked, key=lambda item: item[0]) if ranked else None
        if best is None or not np.isfinite(best[0]):
            return Estimate(float("inf"), NO_METHOD, None)
        return Estimate(best[0], str(best[1].cell[0]), best[1].xy)


def _agreement_label(agreement: float) -> str:
    """지번 이웃들이 한 방향을 가리키는 정도."""
    if agreement >= AGREE_STRONG:
        return "lots9"
    return "lots7" if agreement >= AGREE_FAIR else "lots5"


def _along_cell(place: Along, sub: int, line: Line | None, evidence: str | None) -> Cell:
    """도로를 따라 어림한 후보가 드는 오차표의 칸."""
    reach, how = _cut(place.reach, REACH_M), place.how
    if how == "same":
        return ("same", reach)
    if how == "shape":
        assert line is not None  # noqa: S101 ('shape'는 선이 있을 때만 나온다)
        rough = place.over > SHAPE_OVER_M or line.spread > SPREAD_LIMIT_M
        return ("shape", int(rough), reach, _cut(sub, SUB_EDGES))
    if how == "shape0":
        assert evidence is not None  # noqa: S101 (방향의 근거는 선을 고를 때 정해진다)
        return ("shape0", evidence, _cut(sub, SUB_EDGES))
    return (how, int(sub > NEAR_SUB), reach)


def _is_trusted(key: Key, place: Along, line: Line | None) -> bool:
    if place.how == "same":
        return place.reach <= TRUSTED_SAME_M
    if place.how != "shape" or line is None:
        return False
    return (
        place.reach <= TRUSTED_SHAPE_M
        and key.sub <= TRUSTED_SUB
        and place.over <= SHAPE_OVER_M
        and not line.spread > SPREAD_LIMIT_M
    )


def locate(data: LocateInput, report: Callable[[str], None] = lambda _: None) -> LocateResult:
    """모든 주소의 자리를 만든다. 같은 입력이면 같은 결과다."""
    locator = _Locator(data)
    report(
        f"도로 {len(locator.roads):,}개, 자리를 아는 주소 {len(locator.keys):,}건, "
        f"모르는 주소 {len(locator.unknown):,}건"
    )
    positions, reach = locator.trusted()
    lots = LotNeighbours(positions, locator.lot_of)
    hidden = {code: locator.direction(code, lots, hide=True) for code in locator.roads}
    shown = {code: locator.direction(code, lots, hide=False) for code in locator.roads}
    report(f"믿을 만한 자리 {len(positions):,}곳. 아는 주소를 숨기고 다시 찾습니다.")
    trials = locator.hidden_trials(reach, lots, hidden)
    table = error_table((cell, error, me) for me, found in trials for cell, error in found)
    chosen = [_picked(found, table) for _, found in trials]
    report(f"숨긴 시험 {len(trials):,}번을 마쳤습니다. 모르는 주소의 자리를 어림합니다.")
    estimates = {key: locator.estimate(key, table, lots, shown) for key in locator.unknown}
    return LocateResult(
        building_xy={key: locator.xy[i] for i, key in enumerate(locator.keys)},
        estimates=estimates,
        table=table,
        trials=len(trials),
        bands=hidden_bands(chosen),
    )


def _picked(
    found: Sequence[tuple[Cell, float]], table: Mapping[Cell, float]
) -> tuple[float, float]:
    """한 번의 시험에서 고른 후보의 (예상 오차, 실제 거리). 후보가 없으면 (무한대, 무한대)."""
    ranked = ((expected_error(table, cell), error) for cell, error in found)
    return min(ranked, default=(float("inf"), float("inf")))

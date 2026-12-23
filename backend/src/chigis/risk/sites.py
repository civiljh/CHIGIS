"""분석에 쓸 유산을 고르고, 유형·격자 겹침·몰림 보정을 준비한다 (ADR-0004).

- 유산 코드마다 1건: 지정구역이 있으면 지정구역, 없으면 보호구역을 그 유산의 위치로 쓴다.
- 빼는 유산은 이유를 하나 남긴다. 우선순위: 자연유산 → 속성 없음 → 중분류 없음 → 이전 → 육지 없음.
- 유산이 겹치는 격자마다 `겹친 면적 ÷ 격자 안에 들어온 전체 면적`을 구한다. 유산 하나의 합은 1이다.
- 같은 유형 유산이 대표점 기준 500m 안에 몰려 있으면 그 수로 나눈 값이 가중치다.
"""

import json
import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any, Final, NamedTuple

import geopandas as gpd
import numpy as np
import pyogrio.errors
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.risk.errors import RiskComputationError, RiskInputError
from chigis.risk.heritage_types import (
    TYPE_ORDER,
    HeritageType,
    classify_with_reason,
    clean_text,
    is_natural_heritage,
)
from chigis.risk.params import CELL_SIZE_M, CLUSTER_RADIUS_M

BOUNDARY_LAYER: Final = "boundary"
ZONE_DESIGNATED: Final = "designated"
ZONE_PROTECTION: Final = "protection"
ZONE_KINDS: Final = (ZONE_DESIGNATED, ZONE_PROTECTION)
ANALYSIS_EPSG: Final = 5179
REQUIRED_BOUNDARY_COLUMNS: Final = ("heritage_code", "designation_name", "name", "zone_kind")

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


class ExcludedReason(StrEnum):
    """분석에서 뺀 이유. 값은 risk_model.json의 `excluded_reason`이다."""

    NATURAL_HERITAGE = "natural_heritage"
    NO_ATTRIBUTES = "no_attributes"
    NO_CATEGORY = "no_category"
    RELOCATED = "relocated"
    NO_LAND_CELL = "no_land_cell"


EXCLUSION_TEXT: Final[Mapping[ExcludedReason, str]] = {
    ExcludedReason.NATURAL_HERITAGE: (
        "자연유산(천연기념물·명승·시도자연유산·자연유산자료)은 위험도 계산에서 뺀다."
    ),
    ExcludedReason.NO_ATTRIBUTES: "국가유산청 속성 자료에 없어 유형을 정할 수 없어 뺐다.",
    ExcludedReason.NO_CATEGORY: "중분류가 비어 있어 유형을 추측하지 않고 뺐다.",
    ExcludedReason.RELOCATED: "다른 곳으로 옮겨진 유산이라 구역이 원래 있던 자리가 아니어서 뺐다.",
    ExcludedReason.NO_LAND_CELL: "구역이 육지 분석 격자와 겹치지 않아(바다 등) 계산에 쓰지 않았다.",
}


# --- 유산 읽기 ----------------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class HeritageRecord:
    """유산 코드 하나. `geometry`는 위치로 쓰는 구역(지정구역 우선)의 도형이다."""

    code: str
    name: str | None
    designation_name: str | None
    zone_kind: str
    geometry: BaseGeometry
    has_attributes: bool
    category_major: str | None
    category_mid: str | None
    category_minor: str | None
    era: str | None
    relocated: bool
    type: HeritageType | None
    classified_by: str
    excluded_reason: ExcludedReason | None
    designated_year: int | None = None


@dataclass(frozen=True, eq=False)
class HeritageData:
    """경계 파일과 속성 파일을 읽은 결과. 겹침 계산 전이므로 `no_land_cell`은 아직 모른다."""

    records: tuple[HeritageRecord, ...]
    designated_geometries: tuple[BaseGeometry, ...]
    protection_geometries: tuple[BaseGeometry, ...]


def _read_attributes(path: Path) -> dict[str, dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RiskInputError(f"유산 속성 파일을 읽을 수 없습니다: {path} ({error})") from error
    if not isinstance(payload, dict) or not all(isinstance(v, dict) for v in payload.values()):
        raise RiskInputError(f"유산 속성 파일의 형식이 올바르지 않습니다(코드 → 속성): {path}")
    return {str(code): value for code, value in payload.items()}


def _read_boundary(path: Path) -> Any:
    try:
        frame = gpd.read_file(path, layer=BOUNDARY_LAYER)
    except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as error:
        raise RiskInputError(f"유산 경계 파일을 읽을 수 없습니다: {path} ({error})") from error
    missing = [name for name in REQUIRED_BOUNDARY_COLUMNS if name not in frame.columns]
    if missing:
        raise RiskInputError(f"유산 경계 파일에 열이 없습니다: {', '.join(missing)} ({path})")
    if frame.crs is None or frame.crs.to_epsg() != ANALYSIS_EPSG:
        found = "없음" if frame.crs is None else frame.crs.to_string()
        raise RiskInputError(
            f"유산 경계의 좌표계가 EPSG:{ANALYSIS_EPSG}이 아닙니다(실제: {found}). "
            "좌표계를 추측해 바꾸지 않으므로 멈춥니다."
        )
    if frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise RiskInputError(f"유산 경계에 빈 도형이 있습니다: {path}")
    if not frame.geometry.is_valid.all():
        raise RiskInputError(
            f"유산 경계에 올바르지 않은 도형이 있습니다. 고치지 않고 멈춥니다: {path}"
        )
    unknown = sorted(set(frame["zone_kind"]) - set(ZONE_KINDS))
    if unknown:
        raise RiskInputError(f"유산 경계에 알 수 없는 zone_kind가 있습니다: {', '.join(unknown)}")
    if frame.duplicated(subset=["heritage_code", "zone_kind"]).any():
        raise RiskInputError("유산 경계에서 같은 구역 종류 안에 유산 코드가 중복됩니다.")
    return frame


def _optional_text(value: object) -> str | None:
    return clean_text(value) if isinstance(value, str) else None


def _designated_year(value: object, code: str) -> int | None:
    """지정일("YYYY-MM-DD")의 연도. 값이 없으면 None, 있는데 읽을 수 없으면 오류."""
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value.strip() if isinstance(value, str) else "-").year
    except ValueError as error:
        raise RiskInputError(
            f"유산 {code}의 지정일(designated_on) 형식이 올바르지 않습니다: {value!r}"
        ) from error


def _make_record(
    code: str,
    zone_kind: str,
    geometry: BaseGeometry,
    boundary_designation: str | None,
    boundary_name: str | None,
    attributes: Mapping[str, Any] | None,
) -> HeritageRecord:
    attrs = attributes or {}
    major = _optional_text(attrs.get("category_major"))
    mid = _optional_text(attrs.get("category_mid"))
    minor = _optional_text(attrs.get("category_minor"))
    designation = _optional_text(attrs.get("designation_name")) or boundary_designation
    relocated = bool(attrs.get("relocated")) if attributes is not None else False
    kind: HeritageType | None = None
    classified_by = "속성 자료에 없음"
    reason: ExcludedReason | None = None
    if is_natural_heritage(designation, major):
        reason = ExcludedReason.NATURAL_HERITAGE
        classified_by = "자연유산이라 유형을 정하지 않음"
    elif attributes is None:
        reason = ExcludedReason.NO_ATTRIBUTES
    else:
        kind, classified_by = classify_with_reason(mid, minor)
        if kind is None:
            reason = ExcludedReason.NO_CATEGORY
        elif relocated:
            reason = ExcludedReason.RELOCATED
    return HeritageRecord(
        code=code,
        name=_optional_text(attrs.get("name")) or boundary_name,
        designation_name=designation,
        zone_kind=zone_kind,
        geometry=geometry,
        has_attributes=attributes is not None,
        category_major=major,
        category_mid=mid,
        category_minor=minor,
        era=_optional_text(attrs.get("era")),
        relocated=relocated,
        type=kind,
        classified_by=classified_by,
        excluded_reason=reason,
        designated_year=_designated_year(attrs.get("designated_on"), code),
    )


def load_heritage(boundary_path: Path, attributes_path: Path) -> HeritageData:
    """경계(지정·보호구역)와 속성을 읽어 유산 코드마다 기록 하나를 만든다."""
    frame = _read_boundary(boundary_path)
    attributes = _read_attributes(attributes_path)
    by_zone: dict[str, dict[str, tuple[BaseGeometry, str | None, str | None]]] = {
        zone: {} for zone in ZONE_KINDS
    }
    for row in frame.itertuples(index=False):
        by_zone[row.zone_kind][str(row.heritage_code)] = (
            row.geometry,
            _optional_text(row.designation_name),
            _optional_text(row.name),
        )
    codes = sorted(set(by_zone[ZONE_DESIGNATED]) | set(by_zone[ZONE_PROTECTION]))
    records: list[HeritageRecord] = []
    for code in codes:
        zone = ZONE_DESIGNATED if code in by_zone[ZONE_DESIGNATED] else ZONE_PROTECTION
        geometry, designation, name = by_zone[zone][code]
        records.append(_make_record(code, zone, geometry, designation, name, attributes.get(code)))
    return HeritageData(
        records=tuple(records),
        designated_geometries=tuple(g for g, _, _ in by_zone[ZONE_DESIGNATED].values()),
        protection_geometries=tuple(g for g, _, _ in by_zone[ZONE_PROTECTION].values()),
    )


# --- 격자 겹침 ----------------------------------------------------------------------------------


class CellIndex:
    """분석 격자(육지)를 왼쪽 아래 모서리 좌표로 찾는 색인. 행 번호는 표의 행 순서다."""

    def __init__(self, easting: IntArray, northing: IntArray, cell_size: int = CELL_SIZE_M) -> None:
        if easting.shape != northing.shape or easting.ndim != 1:
            raise RiskComputationError("격자 색인의 easting·northing 개수가 다릅니다.")
        self.easting = easting
        self.northing = northing
        self.cell_size = cell_size
        keys = self._keys(easting // cell_size, northing // cell_size)
        self._order = np.argsort(keys, kind="stable")
        self._sorted_keys = keys[self._order]

    @staticmethod
    def _keys(east_index: IntArray, north_index: IntArray) -> IntArray:
        return np.asarray(east_index * 1_000_000 + north_index, dtype=np.int64)

    def __len__(self) -> int:
        return int(self.easting.size)

    def rows_for(self, east_index: IntArray, north_index: IntArray) -> IntArray:
        """격자 번호(모서리 ÷ 격자 크기)로 행 번호를 찾는다. 분석 격자가 아니면 -1."""
        keys = self._keys(east_index, north_index)
        position = np.minimum(np.searchsorted(self._sorted_keys, keys), len(self) - 1)
        found = self._sorted_keys[position] == keys
        return np.asarray(np.where(found, self._order[position], -1), dtype=np.int64)


@dataclass(frozen=True, eq=False)
class Overlap:
    """도형과 겹치는 분석 격자의 행 번호와 겹친 면적(㎡). 면적이 0보다 큰 격자만 담는다."""

    rows: IntArray
    areas: FloatArray

    @property
    def total_area(self) -> float:
        return float(self.areas.sum())


EMPTY_OVERLAP: Final = Overlap(np.empty(0, dtype=np.int64), np.empty(0, dtype=np.float64))


def polygon_overlap(geometry: BaseGeometry, index: CellIndex) -> Overlap:
    """도형과 겹치는 분석 격자와 겹친 면적. 육지 격자 밖에 걸친 부분은 세지 않는다."""
    size = index.cell_size
    min_x, min_y, max_x, max_y = geometry.bounds
    east = np.arange(math.floor(min_x / size), math.floor(max_x / size) + 1, dtype=np.int64)
    north = np.arange(math.floor(min_y / size), math.floor(max_y / size) + 1, dtype=np.int64)
    east_grid, north_grid = np.meshgrid(east, north, indexing="ij")
    east_flat, north_flat = east_grid.ravel(), north_grid.ravel()
    rows = index.rows_for(east_flat, north_flat)
    land = rows >= 0
    if not land.any():
        return EMPTY_OVERLAP
    rows, east_flat, north_flat = rows[land], east_flat[land], north_flat[land]
    boxes = shapely.box(
        east_flat * size, north_flat * size, (east_flat + 1) * size, (north_flat + 1) * size
    )
    shapely.prepare(geometry)
    touching = shapely.intersects(geometry, boxes)
    if not touching.any():
        return EMPTY_OVERLAP
    rows, boxes = rows[touching], boxes[touching]
    areas = np.full(rows.shape, float(size * size), dtype=np.float64)
    partial = ~shapely.contains(geometry, boxes)
    if partial.any():
        areas[partial] = shapely.area(shapely.intersection(geometry, boxes[partial]))
    positive = areas > 0
    return Overlap(rows[positive], areas[positive])


def zone_flags(geometries: Sequence[BaseGeometry], index: CellIndex) -> NDArray[np.bool_]:
    """구역과 면적이 겹치는 격자는 True."""
    flags = np.zeros(len(index), dtype=np.bool_)
    for geometry in geometries:
        flags[polygon_overlap(geometry, index).rows] = True
    return flags


# --- 분석에 쓰는 유산 ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class SiteSet:
    """분석에 쓰는 유산. (유형 순서, 유산 코드) 순으로 정렬되어 유형마다 연속한 구간이다."""

    records: tuple[HeritageRecord, ...]
    type_slices: Mapping[HeritageType, slice]
    rep_x: FloatArray
    rep_y: FloatArray
    overlap_pointer: IntArray
    overlap_rows: IntArray
    overlap_fractions: FloatArray
    adjacency: FloatArray

    def __len__(self) -> int:
        return len(self.records)

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(record.code for record in self.records)

    @property
    def geometries(self) -> tuple[BaseGeometry, ...]:
        return tuple(record.geometry for record in self.records)

    @property
    def type_indices(self) -> IntArray:
        order = {kind: number for number, kind in enumerate(TYPE_ORDER)}
        return np.array([order[_type_of(r)] for r in self.records], dtype=np.int64)

    def type_sizes(self) -> dict[HeritageType, int]:
        return {
            kind: self.type_slices[kind].stop - self.type_slices[kind].start for kind in TYPE_ORDER
        }

    def site_overlap(self, site: int) -> tuple[IntArray, FloatArray]:
        """유산 하나가 겹치는 격자의 행 번호와 비율(합 1)."""
        start, stop = int(self.overlap_pointer[site]), int(self.overlap_pointer[site + 1])
        return self.overlap_rows[start:stop], self.overlap_fractions[start:stop]


def _type_of(record: HeritageRecord) -> HeritageType:
    if record.type is None:
        raise RiskComputationError(f"유형이 없는 유산이 분석 대상에 들어 있습니다: {record.code}")
    return record.type


def neighbor_matrix(
    kinds: IntArray, rep_x: FloatArray, rep_y: FloatArray, radius_m: float
) -> FloatArray:
    """같은 유형이고 대표점 사이 거리가 radius_m 이하(자신 포함)이면 1인 정사각 행렬."""
    delta_x = rep_x[:, None] - rep_x[None, :]
    delta_y = rep_y[:, None] - rep_y[None, :]
    near = np.hypot(delta_x, delta_y) <= radius_m
    same = kinds[:, None] == kinds[None, :]
    return np.asarray(near & same, dtype=np.float64)


def crowding_weights(multiplicity: FloatArray, adjacency: FloatArray) -> FloatArray:
    """유산마다 `뽑힌 횟수 ÷ 500m 안 같은 유형 유산의 뽑힌 횟수 합(자신 포함)`.

    뽑힌 횟수가 모두 1이면 `1 ÷ 500m 안 같은 유형 유산 수`다. 횟수가 0인 유산은 가중치도 0이고
    이웃의 분모에도 들어가지 않는다. 행렬곱을 쓰지 않아 어떤 환경에서도 같은 값이 나온다.
    """
    crowd = (adjacency * multiplicity[None, :]).sum(axis=1)
    weights = np.zeros_like(crowd)
    positive = multiplicity > 0
    weights[positive] = multiplicity[positive] / crowd[positive]
    return weights


@dataclass(frozen=True, eq=False)
class SiteSelection:
    """유산 선택 결과. `records`는 모든 유산 코드(뺀 것 포함)이고 `sites`는 쓰는 유산이다."""

    records: tuple[HeritageRecord, ...]
    sites: SiteSet
    in_designated: NDArray[np.bool_]
    in_protection: NDArray[np.bool_]

    def excluded_counts(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for record in self.records:
            if record.excluded_reason is not None:
                counts[record.excluded_reason.value] += 1
        return dict(counts)


def _assemble_sites(used: Sequence[HeritageRecord], overlaps: Mapping[str, Overlap]) -> SiteSet:
    order = {kind: number for number, kind in enumerate(TYPE_ORDER)}
    ordered = sorted(used, key=lambda r: (order[_type_of(r)], r.code))
    points = shapely.point_on_surface(np.array([r.geometry for r in ordered], dtype=object))
    rep_x = np.asarray(shapely.get_x(points), dtype=np.float64)
    rep_y = np.asarray(shapely.get_y(points), dtype=np.float64)
    pointer = [0]
    rows: list[IntArray] = []
    fractions: list[FloatArray] = []
    for record in ordered:
        overlap = overlaps[record.code]
        rows.append(overlap.rows)
        fractions.append(overlap.areas / overlap.total_area)
        pointer.append(pointer[-1] + overlap.rows.size)
    slices: dict[HeritageType, slice] = {}
    start = 0
    for kind in TYPE_ORDER:
        count = sum(1 for r in ordered if r.type is kind)
        slices[kind] = slice(start, start + count)
        start += count
    kinds = np.array([order[_type_of(r)] for r in ordered], dtype=np.int64)
    return SiteSet(
        records=tuple(ordered),
        type_slices=slices,
        rep_x=rep_x,
        rep_y=rep_y,
        overlap_pointer=np.array(pointer, dtype=np.int64),
        overlap_rows=np.concatenate(rows) if rows else np.empty(0, dtype=np.int64),
        overlap_fractions=np.concatenate(fractions) if fractions else np.empty(0),
        adjacency=neighbor_matrix(kinds, rep_x, rep_y, CLUSTER_RADIUS_M),
    )


def select_sites(data: HeritageData, index: CellIndex) -> SiteSelection:
    """겹침을 계산해 육지 격자와 겹치지 않는 유산을 빼고, 쓸 유산을 정리한다."""
    overlaps: dict[str, Overlap] = {}
    final: list[HeritageRecord] = []
    for record in data.records:
        if record.excluded_reason is None:
            overlap = polygon_overlap(record.geometry, index)
            if overlap.rows.size == 0:
                record = replace(record, excluded_reason=ExcludedReason.NO_LAND_CELL)
            else:
                overlaps[record.code] = overlap
        final.append(record)
    used = [record for record in final if record.excluded_reason is None]
    if not used:
        raise RiskInputError("위험도 계산에 쓸 수 있는 유산이 하나도 없습니다.")
    return SiteSelection(
        records=tuple(final),
        sites=_assemble_sites(used, overlaps),
        in_designated=zone_flags(data.designated_geometries, index),
        in_protection=zone_flags(data.protection_geometries, index),
    )


# --- 분류 확인표 --------------------------------------------------------------------------------


class _Combination(NamedTuple):
    category_major: str | None
    category_mid: str | None
    category_minor: str | None
    type: str | None
    classified_by: str


def classification_table(records: Sequence[HeritageRecord]) -> list[dict[str, object]]:
    """대분류·중분류·소분류 조합마다 어떤 유형으로 갔는지, 몇 건이 쓰였는지 정리한다.

    규칙에 이름이 없는 중분류는 `living`이 되므로(`classified_by`에 그렇게 적힌다), 잘못 들어간
    조합이 없는지 이 표로 확인한다.
    """
    counts: dict[_Combination, int] = defaultdict(int)
    used: dict[_Combination, int] = defaultdict(int)
    excluded: dict[_Combination, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for record in records:
        key = _Combination(
            record.category_major,
            record.category_mid,
            record.category_minor,
            record.type.value if record.type is not None else None,
            record.classified_by,
        )
        counts[key] += 1
        if record.excluded_reason is None:
            used[key] += 1
        else:
            excluded[key][record.excluded_reason.value] += 1
    order = {kind.value: number for number, kind in enumerate(TYPE_ORDER)}

    def sort_key(key: _Combination) -> tuple[int, str, str, str, str]:
        return (
            order.get(key.type or "", len(order)),
            key.category_major or "",
            key.category_mid or "",
            key.category_minor or "",
            key.classified_by,
        )

    return [
        {
            "category_major": key.category_major,
            "category_mid": key.category_mid,
            "category_minor": key.category_minor,
            "type": key.type,
            "classified_by": key.classified_by,
            "count": counts[key],
            "used": used.get(key, 0),
            "excluded": dict(excluded[key]),
        }
        for key in sorted(counts, key=sort_key)
    ]

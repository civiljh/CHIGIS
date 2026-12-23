"""분석 격자의 값과 ID·위치 조회.

열 이름은 `risk.parquet`의 형식이다. 만든 뒤에는 바꾸지 않아 여러 요청이 함께 읽는다. 점수·거리·
피처는 저장한 형식(float32) 그대로 내준다. 그래야 표시할 때 버리는 규칙이 저장한 등급과 어긋나지
않는다.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray
from shapely.geometry import Point, Polygon, box

from chigis.geo.crs import lonlat_to_analysis
from chigis.geo.errors import CoordinateError, GridError
from chigis.geo.grid import GridSpec
from chigis.store.documents import ComponentKey
from chigis.store.errors import CellNotFoundError, OutsideStudyAreaError, WaterCellError
from chigis.zone.models import HERITAGE_TYPE_KEYS, HeritageTypeKey

_COMPONENT_PREFIXES: Final[Mapping[ComponentKey, str]] = MappingProxyType(
    {"environment": "env", "proximity": "prox", "rule": "rule"}
)


def score_column(kind: HeritageTypeKey) -> str:
    return f"score_{kind}"


def component_column(kind: HeritageTypeKey, component: ComponentKey) -> str:
    return f"{_COMPONENT_PREFIXES[component]}_{kind}"


def nearest_column(kind: HeritageTypeKey) -> str:
    return f"nearest_{kind}_m"


@dataclass(frozen=True)
class CellRecord:
    """분석 격자 하나. `easting`·`northing`은 왼쪽 아래 모서리(EPSG:5179)다."""

    cell_id: str
    easting: int
    northing: int
    cell_size: int
    risk_score: np.float32
    risk_level: int
    dominant_type: HeritageTypeKey
    type_scores: Mapping[HeritageTypeKey, np.float32]
    component_scores: Mapping[tuple[HeritageTypeKey, ComponentKey], np.float32]
    environment_score: np.float32
    environment_level: int
    confidence_score: np.float32
    confidence_level: int
    deductions: Mapping[str, np.float32]  # 격자별 감점(키는 모델의 감점 키)
    uncertainty_score: np.float32
    uncertainty_level: int
    nearest_m: Mapping[HeritageTypeKey, np.float32]
    features: Mapping[str, np.float32]

    @property
    def polygon(self) -> Polygon:
        """격자 정사각형(EPSG:5179)."""
        size = self.cell_size
        return box(self.easting, self.northing, self.easting + size, self.northing + size)

    @property
    def center(self) -> Point:
        """격자 중심(EPSG:5179)."""
        half = self.cell_size / 2
        return Point(self.easting + half, self.northing + half)


@dataclass(frozen=True)
class CellColumns:
    """`features.parquet`와 `risk.parquet`에서 읽은 열. 배열은 모두 같은 격자 순서다."""

    cell_id: Sequence[str]
    easting: NDArray[np.int64]
    northing: NDArray[np.int64]
    dominant_type: Sequence[HeritageTypeKey]
    scores: Mapping[str, NDArray[np.float32]]  # 열 이름 → 점수·감점·거리
    levels: Mapping[str, NDArray[np.int8]]  # 열 이름 → 등급
    features: Mapping[str, NDArray[np.float32]]  # 피처 이름 → 값


class CellLookup:
    """격자 ID나 위치로 분석 격자를 바로 찾는다."""

    def __init__(
        self,
        columns: CellColumns,
        *,
        grid: GridSpec,
        water_ids: Iterable[str],
        components: Mapping[HeritageTypeKey, Sequence[ComponentKey]],
        deductions: Mapping[str, str],
    ) -> None:
        """`components`는 유형별 구성 요소, `deductions`는 감점 키 → 열 이름이다."""
        self._columns = columns
        self._grid = grid
        self._rows = {cell_id: row for row, cell_id in enumerate(columns.cell_id)}
        self._water = frozenset(water_ids)
        self._components = tuple(
            (kind, component) for kind in HERITAGE_TYPE_KEYS for component in components[kind]
        )
        self._deductions = dict(deductions)

    def __len__(self) -> int:
        return len(self._rows)

    def _record(self, row: int) -> CellRecord:
        columns = self._columns
        scores, levels = columns.scores, columns.levels

        def pick(values: Mapping[Any, str]) -> Mapping[Any, np.float32]:
            return MappingProxyType({key: scores[name][row] for key, name in values.items()})

        return CellRecord(
            cell_id=columns.cell_id[row],
            easting=int(columns.easting[row]),
            northing=int(columns.northing[row]),
            cell_size=self._grid.cell_size,
            risk_score=scores["risk_score"][row],
            risk_level=int(levels["risk_level"][row]),
            dominant_type=columns.dominant_type[row],
            type_scores=pick({kind: score_column(kind) for kind in HERITAGE_TYPE_KEYS}),
            component_scores=pick(
                {(kind, part): component_column(kind, part) for kind, part in self._components}
            ),
            environment_score=scores["environment_score"][row],
            environment_level=int(levels["environment_level"][row]),
            confidence_score=scores["data_confidence"][row],
            confidence_level=int(levels["confidence_level"][row]),
            deductions=pick(self._deductions),
            uncertainty_score=scores["prediction_uncertainty"][row],
            uncertainty_level=int(levels["uncertainty_level"][row]),
            nearest_m=pick({kind: nearest_column(kind) for kind in HERITAGE_TYPE_KEYS}),
            features=MappingProxyType(
                {name: values[row] for name, values in columns.features.items()}
            ),
        )

    def by_id(self, cell_id: str) -> CellRecord:
        row = self._rows.get(cell_id)
        if row is not None:
            return self._record(row)
        if cell_id in self._water:
            raise WaterCellError("수면 격자의 ID입니다.")
        raise CellNotFoundError("분석 격자에 없는 ID입니다.")

    def by_position(self, lon: float, lat: float) -> CellRecord:
        try:
            easting, northing = lonlat_to_analysis(lon, lat)
            cell_id = self._grid.locate(easting, northing).cell_id
        except (CoordinateError, GridError):
            # 원래 메시지에는 좌표가 들어 있어 이어 붙이지 않는다.
            raise OutsideStudyAreaError("분석 범위 밖의 위치입니다.") from None
        row = self._rows.get(cell_id)
        if row is not None:
            return self._record(row)
        if cell_id in self._water:
            raise WaterCellError("수면 격자의 위치입니다.")
        raise OutsideStudyAreaError("분석 격자에 없는 위치입니다.")

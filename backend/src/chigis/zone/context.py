"""구역 분석이 읽는 입력(`ZoneContext`).

한 번 만들어 여러 요청에 다시 쓰는 읽기 전용 객체다. 격자 색인은 만들 때 한 번만 계산한다.
열이 빠졌거나 좌표계가 다르거나 값이 범위를 벗어나면 추측하지 않고 만들 때 `ZoneDataError`를
낸다. 파일은 읽지 않는다(호출하는 쪽이 읽어 표로 넘긴다).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from types import MappingProxyType
from typing import Any, Final, Literal, cast

import geopandas as gpd
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from shapely.geometry import MultiPolygon, Polygon

from chigis.geo.crs import ANALYSIS_EPSG, analysis_to_lonlat_array
from chigis.geo.grid import DEFAULT_CELL_SIZE, GridSpec
from chigis.zone.geometry import LonLatBounds
from chigis.zone.models import (
    HERITAGE_TYPE_KEYS,
    AnalysisInfo,
    ClassDefinition,
    HeritageTypeKey,
    ZoneKind,
)
from chigis.zone.overlay import CellIndex

MetricKey = Literal["risk", "confidence", "uncertainty"]
METRIC_KEYS: Final[tuple[MetricKey, ...]] = ("risk", "confidence", "uncertainty")

# 점수 열은 저장한 형식(float32)으로 두고, 등급 열은 저장된 값을 그대로 쓴다.
_SCORE_COLUMNS: Final = (
    "risk_score",
    "data_confidence",
    "prediction_uncertainty",
    "environment_score",
    *(f"score_{key}" for key in HERITAGE_TYPE_KEYS),
)
_LEVEL_COLUMNS: Final = (
    "risk_level",
    "confidence_level",
    "uncertainty_level",
    "environment_level",
)
_TERRAIN_COLUMNS: Final = ("elevation_m", "slope_deg", "dist_water_m")
CELL_COLUMNS: Final = (
    "cell_id",
    "easting",
    "northing",
    *_TERRAIN_COLUMNS,
    *_SCORE_COLUMNS,
    *_LEVEL_COLUMNS,
)
EXCLUDED_COLUMNS: Final = ("cell_id", "easting", "northing", "reason")
HERITAGE_COLUMNS: Final = (
    "heritage_code",
    "name",
    "designation_name",
    "zone_kind",
    "type",
    "era",
)
_ZONE_KINDS: Final = ("designated", "protection")
# 분석 범위의 경위도 범위를 구할 때 변마다 찍는 점 수
_BOUND_POINTS: Final = 101


class ZoneDataError(ValueError):
    """`ZoneContext`에 넣은 자료가 약속한 형식이 아니다."""


@dataclass(frozen=True)
class CellTable:
    """분석 격자. 배열은 모두 같은 순서이고 고칠 수 없다."""

    index: CellIndex
    cell_id: NDArray[np.object_]
    easting: NDArray[np.int64]
    northing: NDArray[np.int64]
    elevation_m: NDArray[np.float64]
    slope_deg: NDArray[np.float64]
    dist_water_m: NDArray[np.float64]
    risk_score: NDArray[np.float32]
    environment_score: NDArray[np.float32]
    data_confidence: NDArray[np.float32]
    prediction_uncertainty: NDArray[np.float32]
    risk_level: NDArray[np.int8]
    environment_level: NDArray[np.int8]
    confidence_level: NDArray[np.int8]
    uncertainty_level: NDArray[np.int8]
    score_by_type: Mapping[HeritageTypeKey, NDArray[np.float32]]


@dataclass(frozen=True)
class HeritageTable:
    """지정·보호구역 도형. 행 하나가 도형 하나이며 배열은 모두 같은 순서다."""

    geometry: NDArray[np.object_]
    code: tuple[str, ...]
    zone_kind: tuple[ZoneKind, ...]
    name: tuple[str, ...]
    designation: tuple[str, ...]
    type: tuple[HeritageTypeKey | None, ...]
    era: tuple[str | None, ...]


def _frozen(array: NDArray[Any]) -> NDArray[Any]:
    array.flags.writeable = False
    return array


def _require_columns(frame: pd.DataFrame, columns: Sequence[str], label: str) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ZoneDataError(f"{label}에 필요한 열이 없습니다: {', '.join(missing)}")


def _numbers(frame: pd.DataFrame, column: str, label: str) -> NDArray[np.float64]:
    series = frame[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ZoneDataError(f"{label}의 {column}은(는) 숫자 열이어야 합니다.")
    values = series.to_numpy(dtype=np.float64, na_value=np.nan, copy=True)
    if not np.isfinite(values).all():
        raise ZoneDataError(f"{label}의 {column}에 값이 없거나 무한대인 행이 있습니다.")
    return values


def _integers(frame: pd.DataFrame, column: str, label: str) -> NDArray[np.int64]:
    values = _numbers(frame, column, label)
    if (values != np.floor(values)).any():
        raise ZoneDataError(f"{label}의 {column}은(는) 정수여야 합니다.")
    return values.astype(np.int64)


def _texts(frame: pd.DataFrame, column: str, label: str) -> NDArray[np.object_]:
    values = frame[column].to_numpy(dtype=object, copy=True)
    if not all(isinstance(value, str) and value.strip() for value in values):
        raise ZoneDataError(f"{label}의 {column}에 비어 있거나 글자가 아닌 값이 있습니다.")
    return values


def _optional_texts(frame: pd.DataFrame, column: str, label: str) -> tuple[str | None, ...]:
    result: list[str | None] = []
    for value in frame[column].to_numpy(dtype=object):
        if isinstance(value, str):
            result.append(value if value.strip() else None)
        elif pd.api.types.is_scalar(value) and pd.isna(value):
            result.append(None)
        else:
            raise ZoneDataError(f"{label}의 {column}에 글자도 빈 값도 아닌 값이 있습니다.")
    return tuple(result)


def _check_corners(
    easting: NDArray[np.int64],
    northing: NDArray[np.int64],
    cell_id: NDArray[np.object_],
    label: str,
) -> None:
    size = DEFAULT_CELL_SIZE
    if (
        (easting % size).any()
        or (northing % size).any()
        or (easting < 0).any()
        or (northing < 0).any()
    ):
        raise ZoneDataError(f"{label}의 easting·northing은 {size}의 배수여야 합니다.")
    expected = GridSpec(size).cell_ids(easting, northing)
    if cell_id.tolist() != expected:
        raise ZoneDataError(f"{label}의 cell_id가 easting·northing과 맞지 않습니다.")


def _cell_table(cells: pd.DataFrame) -> CellTable:
    _require_columns(cells, CELL_COLUMNS, "cells")
    if len(cells) == 0:
        raise ZoneDataError("cells에 분석 격자가 하나도 없습니다.")
    cell_id = _texts(cells, "cell_id", "cells")
    easting = _integers(cells, "easting", "cells")
    northing = _integers(cells, "northing", "cells")
    _check_corners(easting, northing, cell_id, "cells")

    scores = {}
    for column in _SCORE_COLUMNS:
        values = _numbers(cells, column, "cells")
        if (values < 0).any() or (values > 100).any():
            raise ZoneDataError(f"cells의 {column}은(는) 0–100이어야 합니다.")
        scores[column] = _frozen(values.astype(np.float32))
    levels = {}
    for column in _LEVEL_COLUMNS:
        numbers = _integers(cells, column, "cells")
        if (numbers < 1).any() or (numbers > 5).any():
            raise ZoneDataError(f"cells의 {column}은(는) 1–5여야 합니다.")
        levels[column] = _frozen(numbers.astype(np.int8))
    terrain = {column: _frozen(_numbers(cells, column, "cells")) for column in _TERRAIN_COLUMNS}

    return CellTable(
        index=CellIndex(easting, northing, DEFAULT_CELL_SIZE),
        cell_id=_frozen(cell_id),
        easting=_frozen(easting),
        northing=_frozen(northing),
        elevation_m=terrain["elevation_m"],
        slope_deg=terrain["slope_deg"],
        dist_water_m=terrain["dist_water_m"],
        risk_score=scores["risk_score"],
        environment_score=scores["environment_score"],
        data_confidence=scores["data_confidence"],
        prediction_uncertainty=scores["prediction_uncertainty"],
        risk_level=levels["risk_level"],
        environment_level=levels["environment_level"],
        confidence_level=levels["confidence_level"],
        uncertainty_level=levels["uncertainty_level"],
        score_by_type=MappingProxyType({key: scores[f"score_{key}"] for key in HERITAGE_TYPE_KEYS}),
    )


def _water_table(excluded: pd.DataFrame, cells: CellTable) -> CellIndex:
    _require_columns(excluded, EXCLUDED_COLUMNS, "excluded")
    if len(excluded) == 0:
        empty = np.array([], dtype=np.int64)
        return CellIndex(empty, empty, DEFAULT_CELL_SIZE)
    cell_id = _texts(excluded, "cell_id", "excluded")
    easting = _integers(excluded, "easting", "excluded")
    northing = _integers(excluded, "northing", "excluded")
    _check_corners(easting, northing, cell_id, "excluded")
    reasons = _texts(excluded, "reason", "excluded")
    if set(reasons) != {"water"}:
        # 안내 문구가 "수면"이라고 말하므로 다른 이유가 생기면 문구부터 정해야 한다.
        raise ZoneDataError('excluded의 reason은 "water"만 지원합니다.')
    combined = [*cells.cell_id.tolist(), *cell_id.tolist()]
    if len(set(combined)) != len(combined):
        raise ZoneDataError("cells와 excluded에 중복된 격자가 있습니다.")
    return CellIndex(easting, northing, DEFAULT_CELL_SIZE)


def _heritage_table(heritage: gpd.GeoDataFrame) -> HeritageTable:
    if not isinstance(heritage, gpd.GeoDataFrame):
        raise ZoneDataError("heritage는 GeoDataFrame이어야 합니다.")
    _require_columns(heritage, (*HERITAGE_COLUMNS, "geometry"), "heritage")
    if heritage.crs is None:
        raise ZoneDataError(f"heritage에 좌표계가 없습니다. EPSG:{ANALYSIS_EPSG}이어야 합니다.")
    if heritage.crs.to_epsg() != ANALYSIS_EPSG:
        raise ZoneDataError(f"heritage의 좌표계는 EPSG:{ANALYSIS_EPSG}이어야 합니다.")

    geometries = np.array(list(heritage.geometry), dtype=object)
    for geometry in geometries:
        if geometry is None or geometry.is_empty:
            raise ZoneDataError("heritage에 비어 있는 도형이 있습니다.")
        if not isinstance(geometry, Polygon | MultiPolygon):
            raise ZoneDataError("heritage의 도형은 면(Polygon, MultiPolygon)이어야 합니다.")
        if not geometry.is_valid:
            raise ZoneDataError("heritage에 올바르지 않은 도형이 있습니다.")

    kinds = _texts(heritage, "zone_kind", "heritage")
    if not set(kinds) <= set(_ZONE_KINDS):
        raise ZoneDataError("heritage의 zone_kind는 designated, protection만 됩니다.")
    types = _optional_texts(heritage, "type", "heritage")
    if not {value for value in types if value is not None} <= set(HERITAGE_TYPE_KEYS):
        raise ZoneDataError("heritage의 type은 유형 코드 또는 빈 값이어야 합니다.")

    return HeritageTable(
        geometry=_frozen(geometries),
        code=tuple(_texts(heritage, "heritage_code", "heritage")),
        zone_kind=cast("tuple[ZoneKind, ...]", tuple(kinds)),
        name=tuple(_texts(heritage, "name", "heritage")),
        designation=tuple(_texts(heritage, "designation_name", "heritage")),
        type=cast("tuple[HeritageTypeKey | None, ...]", types),
        era=_optional_texts(heritage, "era", "heritage"),
    )


def _check_classes(
    classes: Mapping[str, Sequence[ClassDefinition]],
) -> Mapping[MetricKey, tuple[ClassDefinition, ...]]:
    result: dict[MetricKey, tuple[ClassDefinition, ...]] = {}
    for key in METRIC_KEYS:
        levels = tuple(classes.get(key, ()))
        ordered = [item.level for item in levels] == [1, 2, 3, 4, 5]
        contiguous = all(
            item.min <= item.max == following.min for item, following in pairwise(levels)
        )
        if not (ordered and contiguous):
            raise ZoneDataError(f"classes의 {key}는 1–5 등급이 이어져야 합니다.")
        result[key] = levels
    return MappingProxyType(result)


def _check_strings(values: Sequence[str], label: str) -> tuple[str, ...]:
    if isinstance(values, str) or not all(isinstance(value, str) for value in values):
        raise ZoneDataError(f"{label}은(는) 문자열 목록이어야 합니다.")
    return tuple(values)


def _study_bounds(cells: CellTable, water: CellIndex) -> LonLatBounds:
    boxes = np.concatenate([cells.index.boxes, water.boxes])
    bounds = np.array([box.bounds for box in boxes], dtype=np.float64)
    west, south = bounds[:, 0].min(), bounds[:, 1].min()
    east, north = bounds[:, 2].max(), bounds[:, 3].max()
    along_x = np.linspace(west, east, _BOUND_POINTS)
    along_y = np.linspace(south, north, _BOUND_POINTS)
    lon, lat = analysis_to_lonlat_array(
        np.concatenate(
            [along_x, along_x, np.full_like(along_y, west), np.full_like(along_y, east)]
        ),
        np.concatenate(
            [np.full_like(along_x, south), np.full_like(along_x, north), along_y, along_y]
        ),
    )
    return float(lon.min()), float(lat.min()), float(lon.max()), float(lat.max())


class ZoneContext:
    """구역 분석의 입력 자료. 만든 뒤에는 바꿀 수 없다.

    - `cells`: 분석 격자(`CELL_COLUMNS`). 점수는 0–100, 등급은 1–5
    - `excluded`: 분석에서 뺀 수면 격자(`EXCLUDED_COLUMNS`, reason은 `water`)
    - `heritage`: 지정·보호구역 도형(EPSG:5179, `HERITAGE_COLUMNS`)
    - `classes`: `risk`, `confidence`, `uncertainty`의 등급 이름과 경계
    - `analysis`, `limitations`, `source_ids`: 응답에 그대로 싣는 값
    """

    def __init__(
        self,
        *,
        cells: pd.DataFrame,
        excluded: pd.DataFrame,
        heritage: gpd.GeoDataFrame,
        classes: Mapping[str, Sequence[ClassDefinition]],
        analysis: AnalysisInfo,
        limitations: Sequence[str],
        source_ids: Sequence[str],
    ) -> None:
        if not isinstance(analysis, AnalysisInfo):
            raise ZoneDataError("analysis는 AnalysisInfo여야 합니다.")
        self._analysis = analysis
        self._limitations = _check_strings(limitations, "limitations")
        self._source_ids = _check_strings(source_ids, "source_ids")
        self._classes = _check_classes(classes)
        self._cells = _cell_table(cells)
        self._water = _water_table(excluded, self._cells)
        self._heritage = _heritage_table(heritage)
        self._study_bounds = _study_bounds(self._cells, self._water)

    @property
    def cells(self) -> CellTable:
        return self._cells

    @property
    def water(self) -> CellIndex:
        return self._water

    @property
    def heritage(self) -> HeritageTable:
        return self._heritage

    @property
    def classes(self) -> Mapping[MetricKey, tuple[ClassDefinition, ...]]:
        return self._classes

    @property
    def analysis(self) -> AnalysisInfo:
        return self._analysis

    @property
    def limitations(self) -> tuple[str, ...]:
        return self._limitations

    @property
    def source_ids(self) -> tuple[str, ...]:
        return self._source_ids

    @property
    def study_bounds(self) -> LonLatBounds:
        """분석 격자(수면 포함) 전체의 경위도 범위."""
        return self._study_bounds

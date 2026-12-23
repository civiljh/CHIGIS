"""경계와 수계 벡터 자료를 읽고, 격자 중심에서 하천까지의 거리를 구한다.

모든 벡터는 EPSG:5179(미터)이어야 하며, 거리는 그 평면에서 잰다.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import geopandas as gpd
import numpy as np
import pyogrio.errors
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import ANALYSIS_CRS, ANALYSIS_EPSG
from chigis.geo.errors import InputDataError
from chigis.geo.features import OSM_DATASET

BOUNDARY_LAYER: Final = "boundary"
WATERWAYS_LAYER: Final = "waterways"
BOUNDARY_LABEL: Final = f"행정경계 자료({OSM_DATASET})"
WATERWAYS_LABEL: Final = f"수계 자료({OSM_DATASET})"

RIVER: Final = "river"
STREAM: Final = "stream"
CANAL: Final = "canal"
WATERWAY_KINDS: Final = frozenset({RIVER, STREAM, CANAL})

FloatArray = NDArray[np.float64]


def _read_layer(path: Path, layer: str, label: str) -> Any:
    try:
        frame = gpd.read_file(path, layer=layer)
    except (pyogrio.errors.DataSourceError, pyogrio.errors.DataLayerError) as error:
        raise InputDataError(
            f"{label}의 '{layer}' 레이어를 읽을 수 없습니다: {path} ({error})"
        ) from error
    if frame.crs is None:
        raise InputDataError(
            f"{label}에 좌표계 정보가 없습니다: {path}. "
            f"좌표계를 추측하지 않으므로 중단합니다. {ANALYSIS_CRS}이어야 합니다."
        )
    if frame.crs.to_epsg() != ANALYSIS_EPSG:
        raise InputDataError(
            f"{label}의 좌표계가 기대와 다릅니다. 기대: {ANALYSIS_CRS}, "
            f"실제: {frame.crs.to_string()} ({path}). 좌표계를 추측해 바꾸지 않으므로 중단합니다."
        )
    if frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise InputDataError(f"{label}에 빈 도형이 있습니다: {path}")
    return frame


def read_boundary(path: Path) -> BaseGeometry:
    """경주시 경계(바다를 포함할 수 있다). 1건이어야 하며, 유효하지 않으면 고치지 않고 멈춘다."""
    frame = _read_layer(path, BOUNDARY_LAYER, BOUNDARY_LABEL)
    if len(frame) != 1:
        raise InputDataError(f"{BOUNDARY_LABEL}: {len(frame)}건입니다. 1건이어야 합니다: {path}")
    geometry: BaseGeometry = frame.geometry.iloc[0]
    if geometry.geom_type not in ("Polygon", "MultiPolygon"):
        raise InputDataError(
            f"{BOUNDARY_LABEL}의 도형이 {geometry.geom_type}입니다. "
            f"면(Polygon)이어야 합니다: {path}"
        )
    if not geometry.is_valid:
        raise InputDataError(f"{BOUNDARY_LABEL}의 도형이 유효하지 않습니다: {path}")
    return geometry


@dataclass(frozen=True, eq=False)
class Waterways:
    """거리 계산에 쓰는 수계. canal은 근대 시설이 많아 두 목록 어디에도 넣지 않는다."""

    river_or_stream: tuple[BaseGeometry, ...]
    river: tuple[BaseGeometry, ...]


def read_waterways(path: Path) -> Waterways:
    """수계를 읽는다. 경계 안으로 자르지 않고 전체를 쓴다."""
    frame = _read_layer(path, WATERWAYS_LAYER, WATERWAYS_LABEL)
    if "kind" not in frame.columns:
        raise InputDataError(f"{WATERWAYS_LABEL}에 kind 열이 없습니다: {path}")
    if frame["kind"].isna().any():
        raise InputDataError(f"{WATERWAYS_LABEL}의 kind에 빈 값이 있습니다: {path}")
    unknown = sorted(set(frame["kind"]) - WATERWAY_KINDS)
    if unknown:
        raise InputDataError(
            f"{WATERWAYS_LABEL}에 알 수 없는 kind 값이 있습니다: {', '.join(unknown)}. "
            f"허용: {', '.join(sorted(WATERWAY_KINDS))}. 추측해 분류하지 않으므로 중단합니다."
        )
    bad_types = sorted(set(frame.geom_type) - {"LineString", "MultiLineString"})
    if bad_types:
        raise InputDataError(
            f"{WATERWAYS_LABEL}에 선이 아닌 도형이 있습니다: {', '.join(bad_types)} ({path})"
        )
    kinds = frame["kind"].to_numpy()
    geometries = frame.geometry.to_numpy()
    river = tuple(geometries[kinds == RIVER])
    river_or_stream = tuple(geometries[(kinds == RIVER) | (kinds == STREAM)])
    if not river:
        raise InputDataError(f"{WATERWAYS_LABEL}에 river가 없어 dist_river_m을 계산할 수 없습니다.")
    return Waterways(river_or_stream, river)


def nearest_distances(
    lines: tuple[BaseGeometry, ...], easting: FloatArray, northing: FloatArray
) -> FloatArray:
    """점마다 가장 가까운 선까지의 거리(m)."""
    if not lines:
        raise InputDataError("거리를 잴 하천이 없습니다.")
    points = shapely.points(easting, northing)
    tree = shapely.STRtree(np.array(lines, dtype=object))
    # 같은 거리의 선이 여럿이어도 거리는 같으므로 하나만 받는다.
    pairs, distances = tree.query_nearest(points, return_distance=True, all_matches=False)
    result = np.full(easting.shape, np.nan)
    result[pairs[0]] = distances
    return result

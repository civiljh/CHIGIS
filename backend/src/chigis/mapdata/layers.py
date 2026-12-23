"""참고 레이어 GeoJSON (docs/API.md 2장). 지정·보호구역만 담고 비지정 유적의 위치는 넣지 않는다.

좌표는 `screen` 모듈의 규칙(경도·위도 6자리)을 따른다. 값이 없으면 `null`이다.
"""

import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import LineString, MultiLineString, mapping
from shapely.geometry.base import BaseGeometry

from chigis.geo.grid import DEFAULT_CELL_SIZE
from chigis.mapdata.models import HeritageShape, Waterway
from chigis.mapdata.screen import screen_line, screen_polygon, to_screen
from chigis.risk.errors import OutputCheckError, RiskInputError
from chigis.risk.sites import ZONE_DESIGNATED, ZONE_KINDS

WATERWAY_DISTANCE_M: Final = 2000.0
WATERWAY_SIMPLIFY_M: Final = 3.0
HERITAGE_SIMPLIFY_M: Final = 1.0
EXCLUDED_REASONS: Final = ("water",)
# 합친 면적과 격자 수 × 격자 면적의 차이 허용치(㎡)
_AREA_TOLERANCE_M2: Final = 1.0


def _feature(geometry: BaseGeometry, properties: Mapping[str, str | None]) -> dict[str, Any]:
    return {"type": "Feature", "geometry": mapping(geometry), "properties": dict(properties)}


def _collection(features: Iterable[Mapping[str, Any]]) -> bytes:
    payload = {"type": "FeatureCollection", "features": list(features)}
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return (text + "\n").encode("utf-8")


def boundary_geojson(city: BaseGeometry) -> bytes:
    """경주시 경계선. 조각의 바깥 고리와 구멍을 모두 선으로 담는다."""
    lines = [
        LineString(ring.coords)
        for part in shapely.get_parts(city)
        for ring in (part.exterior, *part.interiors)
    ]
    outline = lines[0] if len(lines) == 1 else MultiLineString(lines)
    return _collection([_feature(to_screen(outline), {})])


def excluded_geojson(
    easting: NDArray[np.int64], northing: NDArray[np.int64], reasons: Sequence[str]
) -> bytes:
    """분석에서 뺀 격자를 이유마다 한 면으로 합친다."""
    unknown = sorted(set(reasons) - set(EXCLUDED_REASONS))
    if unknown:
        raise RiskInputError(
            f"excluded_cells.parquet에 알 수 없는 제외 이유가 있습니다: {', '.join(unknown)}"
        )
    size = DEFAULT_CELL_SIZE
    features = []
    for reason in EXCLUDED_REASONS:
        rows = np.array([index for index, value in enumerate(reasons) if value == reason])
        if rows.size == 0:
            continue
        east = easting[rows].astype(np.float64)
        north = northing[rows].astype(np.float64)
        merged = shapely.union_all(shapely.box(east, north, east + size, north + size))
        if abs(shapely.area(merged) - rows.size * size * size) > _AREA_TOLERANCE_M2:
            raise OutputCheckError("합친 제외 영역의 면적이 격자 수와 맞지 않습니다.")
        features.append(_feature(to_screen(merged), {"reason": reason}))
    return _collection(features)


def waterways_geojson(waterways: Sequence[Waterway], city: BaseGeometry) -> bytes:
    """시 경계 안이거나 2km 안에 있는 하천. 선을 자르지 않고 통째로 담는다."""
    shapely.prepare(city)
    geometries = np.array([item.geometry for item in waterways], dtype=object)
    near = shapely.dwithin(city, geometries, WATERWAY_DISTANCE_M)
    features = [
        _feature(
            screen_line(item.geometry, WATERWAY_SIMPLIFY_M),
            {"kind": item.kind, "name": item.name},
        )
        for item, keep in zip(waterways, near.tolist(), strict=True)
        if keep
    ]
    return _collection(features)


def ordered_shapes(shapes: Iterable[HeritageShape]) -> list[HeritageShape]:
    """코드 순, 같은 유산은 지정구역이 먼저."""
    return sorted(shapes, key=lambda s: (s.code, ZONE_KINDS.index(s.zone_kind)))


def _heritage_properties(shape: HeritageShape) -> dict[str, str | None]:
    return {
        "code": shape.code,
        "name": shape.name,
        "designation": shape.designation,
        "zone": shape.zone_kind,
        "type": shape.type,
    }


def heritage_geojson(shapes: Sequence[HeritageShape]) -> bytes:
    """지정·보호구역 면. 도형마다 1건."""
    return _collection(
        _feature(screen_polygon(item.geometry, HERITAGE_SIMPLIFY_M), _heritage_properties(item))
        for item in ordered_shapes(shapes)
    )


def primary_shapes(shapes: Sequence[HeritageShape]) -> list[HeritageShape]:
    """유산 코드마다 1건: 지정구역이 있으면 지정구역, 없으면 보호구역."""
    chosen: dict[str, HeritageShape] = {}
    for item in ordered_shapes(shapes):
        if item.code not in chosen or item.zone_kind == ZONE_DESIGNATED:
            chosen[item.code] = item
    return list(chosen.values())


def heritage_points_geojson(shapes: Sequence[HeritageShape]) -> bytes:
    """유산마다 점 1개(원본 도형 위의 점)."""
    return _collection(
        _feature(
            to_screen(shapely.point_on_surface(item.geometry)),
            _heritage_properties(item),
        )
        for item in primary_shapes(shapes)
    )

"""만든 지정·보호구역 레이어를 다시 읽어, 빠진 유산이나 사라진 면이 없는지 확인한다.

단순화와 6자리 반올림은 좌표만 조금 바꾼다. 그래서 (1) 도형과 점이 유산 코드마다 있고, (2) 원본의
모든 조각 안쪽 점이 화면 도형에서 0.5m 안에 있으며, (3) 면적 차이가 단순화(10%, 최대 거리 1m)와
반올림(약 10cm)으로 설명되는 범위 안인지 본다.
"""

import json
from collections.abc import Sequence
from typing import Any, Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from chigis.geo.crs import lonlat_to_analysis_array
from chigis.mapdata.layers import HERITAGE_SIMPLIFY_M, ordered_shapes
from chigis.mapdata.models import HeritageShape
from chigis.mapdata.screen import MAX_AREA_CHANGE
from chigis.risk.errors import OutputCheckError

PART_TOLERANCE_M: Final = 0.5
# 6자리 반올림으로 꼭짓점이 움직이는 거리의 넉넉한 상한(m)
_ROUNDING_M: Final = 0.1


def _analysis(geometry: BaseGeometry) -> BaseGeometry:
    def convert(coords: NDArray[np.float64]) -> NDArray[np.float64]:
        easting, northing = lonlat_to_analysis_array(coords[:, 0], coords[:, 1])
        return np.column_stack([easting, northing])

    return shapely.transform(geometry, convert)


def _features(data: bytes) -> list[dict[str, Any]]:
    features: list[dict[str, Any]] = json.loads(data)["features"]
    return features


def _check_shape(feature: dict[str, Any], original: HeritageShape) -> None:
    label = f"{original.code}({original.zone_kind})"
    screen = _analysis(shape(feature["geometry"]))
    parts = shapely.get_parts(original.geometry)
    gap = shapely.distance(screen, shapely.point_on_surface(parts))
    if (gap > PART_TOLERANCE_M).any():
        raise OutputCheckError(f"지정구역 레이어에서 {label}의 일부 조각이 사라졌습니다.")
    area, perimeter = original.geometry.area, original.geometry.length
    allowed = min(MAX_AREA_CHANGE * area, HERITAGE_SIMPLIFY_M * perimeter) + _ROUNDING_M * perimeter
    if abs(screen.area - area) > allowed:
        raise OutputCheckError(
            f"지정구역 레이어에서 {label}의 면적이 원본과 크게 다릅니다. "
            f"(원본 {area:,.1f}㎡, 화면 {screen.area:,.1f}㎡)"
        )


def check_heritage_layers(heritage: bytes, points: bytes, shapes: Sequence[HeritageShape]) -> None:
    """`heritage.geojson`·`heritage_points.geojson`이 원본 도형과 맞는지 확인한다."""
    originals = ordered_shapes(shapes)
    features = _features(heritage)
    keys = [(f["properties"]["code"], f["properties"]["zone"]) for f in features]
    if keys != [(s.code, s.zone_kind) for s in originals]:
        raise OutputCheckError("지정구역 레이어의 유산 목록이 경계 자료와 다릅니다.")
    for feature, original in zip(features, originals, strict=True):
        _check_shape(feature, original)
    point_codes = [f["properties"]["code"] for f in _features(points)]
    if point_codes != sorted({s.code for s in originals}):
        raise OutputCheckError("점 레이어의 유산 목록이 경계 자료와 다릅니다.")

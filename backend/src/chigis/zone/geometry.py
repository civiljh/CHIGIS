"""요청의 경위도 다각형을 EPSG:5179 도형으로 바꾸고 검사한다 (docs/API.md 6장, ADR-0006).

검사 순서: 고리의 점 수·닫힘·꼭짓점 수 → 도형의 올바름 → 좌표 범위 → 변 나누기와 좌표 변환 → 면적.
분석 격자와 겹치는지는 격자를 아는 `zone.analyze`가 판단한다.

잘못된 도형은 고치지 않는다. GEOS와 좌표 변환의 오류 원문에는 보낸 좌표가 들어 있으므로
옮기지 않고 고정된 한국어 문장만 쓴다.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import MultiPolygon, Polygon

from chigis.geo import crs
from chigis.zone import errors
from chigis.zone.models import PolygonGeometry

MAX_VERTICES: Final = 2000
MIN_AREA_M2: Final = 100.0
MAX_AREA_M2: Final = 100_000_000.0  # 100㎢
# 이보다 작은 면적 차이(표시하면 0.0㎡)는 좌표를 바꾸며 생긴 오차로 본다.
AREA_NOISE_M2: Final = 0.05
# 이 길이(도)로 변을 나누면 경주 부근에서 100m를 넘지 않는다(남북 약 99.9m, 동서 약 81m).
MAX_SEGMENT_DEG: Final = 0.0009
# 둘레의 한계(약 300km, 방향에 따라 270–330km). 현실의 구역에서는 나오지 않는 길이이며,
# 요청 하나가 서버를 오래 붙잡는 것을 막는다(계산 시간은 둘레의 제곱에 가깝게 늘어난다).
MAX_BOUNDARY_DEG: Final = 3.0
COORDINATE_DECIMALS: Final = 6

REASON_TOO_FEW_POINTS: Final = "고리에는 점이 4개 이상(마지막 점은 첫 점과 같음) 필요합니다."
REASON_NOT_CLOSED: Final = "고리가 닫혀 있지 않습니다. 첫 좌표와 마지막 좌표가 같아야 합니다."
REASON_TOO_MANY_VERTICES: Final = f"꼭짓점이 너무 많습니다. {MAX_VERTICES:,}개 이하로 그려 주세요."
REASON_TOO_LONG: Final = "선의 전체 길이가 너무 깁니다(약 300km까지). 모양을 단순하게 그려 주세요."
REASON_OTHER: Final = "도형이 올바르지 않습니다."

# GEOS의 사유 문구 앞부분 → 한국어 사유
_REASONS: Final = (
    ("Self-intersection", "선이 서로 교차합니다."),
    ("Ring Self-intersection", "선이 서로 교차합니다."),
    ("Hole lies outside shell", "구멍이 바깥 고리 밖에 있습니다."),
    ("Holes are nested", "구멍 안에 다른 구멍이 있습니다."),
    ("Interior is disconnected", "구멍 때문에 구역이 둘 이상으로 나뉩니다."),
    ("Duplicate Rings", "같은 고리가 두 번 들어 있습니다."),
    ("Too few points", "넓이가 있는 모양이 아닙니다."),
)

LonLatBounds = tuple[float, float, float, float]  # (서, 남, 동, 북)
Rings = Sequence[Sequence[tuple[float, float]]]
AreaGeometry = Polygon | MultiPolygon


@dataclass(frozen=True)
class AreaShape:
    """분석 좌표계의 면과 응답에 싣는 도형 정보. `center`와 `bounds`는 경위도다.

    개발 대안에서 여러 구역을 합친 모양은 `MultiPolygon`일 수 있다.
    """

    polygon: AreaGeometry
    area_m2: float
    perimeter_m: float
    center: tuple[float, float]
    bounds: LonLatBounds


@dataclass(frozen=True)
class ZoneShape(AreaShape):
    """요청의 구역 하나. 도형은 `Polygon`이다."""

    polygon: Polygon


def _check_rings(rings: Rings) -> None:
    for ring in rings:
        if len(ring) < 4:
            raise errors.invalid_geometry(REASON_TOO_FEW_POINTS)
        if ring[0] != ring[-1]:
            raise errors.invalid_geometry(REASON_NOT_CLOSED)
    if sum(len(ring) - 1 for ring in rings) > MAX_VERTICES:
        raise errors.invalid_geometry(REASON_TOO_MANY_VERTICES)


def _check_valid(polygon: Polygon) -> None:
    if shapely.is_valid(polygon):
        return
    found = shapely.is_valid_reason(polygon)
    reason = next((text for prefix, text in _REASONS if found.startswith(prefix)), REASON_OTHER)
    raise errors.invalid_geometry(reason)


def _extent(rings: Rings) -> LonLatBounds:
    points = np.array([point for ring in rings for point in ring], dtype=np.float64)
    west, south = points.min(axis=0)
    east, north = points.max(axis=0)
    return float(west), float(south), float(east), float(north)


def _check_range(extent: LonLatBounds, study_bounds: LonLatBounds) -> None:
    west, south, east, north = extent
    if (
        crs.LON_RANGE[0] <= west
        and east <= crs.LON_RANGE[1]
        and crs.LAT_RANGE[0] <= south
        and north <= crs.LAT_RANGE[1]
    ):
        return
    study_west, study_south, study_east, study_north = study_bounds
    touches = (
        west <= study_east and east >= study_west and south <= study_north and north >= study_south
    )
    raise errors.too_large() if touches else errors.outside_study_area()


def _to_analysis(lonlat: NDArray[np.float64]) -> NDArray[np.float64]:
    easting, northing = crs.lonlat_to_analysis_array(lonlat[:, 0], lonlat[:, 1])
    return np.column_stack((easting, northing))


def build_zone_shape(geometry: PolygonGeometry, study_bounds: LonLatBounds) -> ZoneShape:
    """요청의 `geometry`를 검사해 EPSG:5179 다각형으로 바꾼다. 문제가 있으면 `AppError`(422).

    `study_bounds`는 분석 격자 전체의 경위도 범위다. 좌표가 변환할 수 있는 범위를 벗어날 때
    "너무 넓음"과 "범위 밖"을 가르는 데 쓴다.
    """
    rings = geometry.coordinates
    _check_rings(rings)
    lonlat = Polygon(rings[0], rings[1:])
    _check_valid(lonlat)
    extent = _extent(rings)
    _check_range(extent, study_bounds)
    if lonlat.length > MAX_BOUNDARY_DEG:
        # 넓은 도형에 "모양을 단순하게"라고 안내하면 도움이 되지 않으므로 넓이를 먼저 본다.
        # 변을 나누지 않고 꼭짓점만 바꾼 어림값이며, 어느 오류로 알릴지 고를 때만 쓴다.
        rough: Polygon = shapely.transform(lonlat, _to_analysis)
        if rough.area > MAX_AREA_M2 + AREA_NOISE_M2:
            raise errors.too_large()
        raise errors.invalid_geometry(REASON_TOO_LONG)

    # 경위도에서 곧은 변은 5179에서 휘어지므로 잘게 나눈 뒤에 바꾼다.
    polygon: Polygon = shapely.transform(shapely.segmentize(lonlat, MAX_SEGMENT_DEG), _to_analysis)
    _check_valid(polygon)

    area = float(polygon.area)
    if area < MIN_AREA_M2 - AREA_NOISE_M2:
        raise errors.too_small()
    if area > MAX_AREA_M2 + AREA_NOISE_M2:
        raise errors.too_large()

    shape = shape_of(polygon, extent)
    return ZoneShape(polygon, shape.area_m2, shape.perimeter_m, shape.center, shape.bounds)


def shape_of(geometry: AreaGeometry, extent: LonLatBounds) -> AreaShape:
    """EPSG:5179 도형과 그 경위도 범위로 응답의 도형 정보를 만든다. 검사는 하지 않는다."""
    centroid = geometry.centroid
    lon, lat = crs.analysis_to_lonlat(centroid.x, centroid.y)
    west, south, east, north = extent
    return AreaShape(
        polygon=geometry,
        area_m2=float(geometry.area),
        perimeter_m=float(geometry.length),
        center=(round(lon, COORDINATE_DECIMALS), round(lat, COORDINATE_DECIMALS)),
        bounds=(
            round(west, COORDINATE_DECIMALS),
            round(south, COORDINATE_DECIMALS),
            round(east, COORDINATE_DECIMALS),
            round(north, COORDINATE_DECIMALS),
        ),
    )

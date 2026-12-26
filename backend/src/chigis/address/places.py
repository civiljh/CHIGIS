"""EPSG:5179의 자리와 범위를 화면이 쓰는 WGS84(소수 6자리)로 바꾼다."""

from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

from chigis.address.areas import Area
from chigis.address.roads import FloatArray
from chigis.address.search import Basis, Place, Source
from chigis.address.settings import AREA_MARGIN_M
from chigis.geo.crs import analysis_to_lonlat_array

_DIGITS = 6


class Spot(NamedTuple):
    """주소 하나의 자리(EPSG:5179). `xy`가 없으면 `area`의 범위만 안다."""

    source: Source
    basis: Basis
    xy: FloatArray | None
    within_m: int | None
    box_m: float
    """점일 때 지도 범위의 반지름."""
    area: Area | None


def point_spot(
    source: Source, basis: Basis, xy: FloatArray, within_m: int | None, box_m: float
) -> Spot:
    return Spot(source, basis, xy, within_m, box_m, None)


def area_spot(area: Area, basis: Basis | None = None) -> Spot:
    return Spot("area", basis or area.kind, None, None, 0.0, area)


def _box(spot: Spot) -> FloatArray:
    """[x0, y0, x1, y1]. 점은 반지름만큼, 범위는 여백만큼 넓힌다."""
    if spot.xy is not None:
        x, y = spot.xy
        return np.array([x - spot.box_m, y - spot.box_m, x + spot.box_m, y + spot.box_m])
    assert spot.area is not None  # noqa: S101 (점이 없으면 범위가 있다)
    margin = AREA_MARGIN_M
    box: FloatArray = spot.area.box + np.array([-margin, -margin, margin, margin])
    return box


def _lonlat(east: FloatArray, north: FloatArray) -> tuple[FloatArray, FloatArray]:
    lon, lat = analysis_to_lonlat_array(east, north)
    return np.round(lon, _DIGITS), np.round(lat, _DIGITS)


def to_places(spots: Sequence[Spot]) -> list[Place]:
    """여러 자리를 한 번에 바꾼다. 범위는 네 모서리를 옮긴 뒤의 가장 작은 네모다."""
    if not spots:
        return []
    boxes = np.array([_box(spot) for spot in spots])
    east = boxes[:, [0, 2, 2, 0]]
    north = boxes[:, [1, 1, 3, 3]]
    lon, lat = _lonlat(east.ravel(), north.ravel())
    lon, lat = lon.reshape(east.shape), lat.reshape(north.shape)
    bounds = np.column_stack((lon.min(1), lat.min(1), lon.max(1), lat.max(1)))
    # 점이 없는 곳은 (0, 0)으로 채워 함께 바꾸지 않는다(좌표 범위 검사에 걸린다).
    points = [spot.xy for spot in spots if spot.xy is not None]
    point_lon, point_lat = _lonlat(*np.array(points).T) if points else (np.zeros(0), np.zeros(0))
    converted = iter(zip(point_lon.tolist(), point_lat.tolist(), strict=True))
    places = []
    for spot, box in zip(spots, bounds.tolist(), strict=True):
        point = next(converted) if spot.xy is not None else (None, None)
        name = spot.area.name if spot.xy is None and spot.area else None
        places.append(
            Place(spot.source, spot.basis, point[0], point[1], spot.within_m, tuple(box), name)
        )
    return places

"""대안 분석 시험용 도우미. 인공 격자와 유산(`tests.zone.support`)만 쓴다.

면적을 손으로 계산하는 시험은 EPSG:5179 도형으로 `analyze_shapes`를 직접 부른다. 요청을 거치면
경위도를 왕복하며 변이 조금 휘어 아주 작은 겹침이 이웃 칸에 섞인다.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from shapely.geometry import Polygon, box

from chigis.alternatives.analyze import ZoneInput, analyze_alternative, analyze_shapes
from chigis.alternatives.models import AlternativeAnalysis, AlternativeRequest
from chigis.i18n.language import Language
from chigis.zone.analyze import analyze_shape, analyze_zone
from chigis.zone.context import ZoneContext
from chigis.zone.geometry import ZoneShape
from chigis.zone.models import DevelopmentConditions, ZoneAnalysis, ZoneRequest
from tests.zone.support import BASE_E, BASE_N, Point5179, polygon_geometry, rectangle

NOW = datetime(2026, 12, 31, 3, 0, tzinfo=UTC)
ZONE_NAME = "시험 구역"


def at(west: float, south: float, east: float, north: float) -> Polygon:
    """격자 원점에서 잰 직사각형(m)."""
    return box(BASE_E + west, BASE_N + south, BASE_E + east, BASE_N + north)


def ring_at(west: float, south: float, east: float, north: float) -> list[Point5179]:
    return rectangle(BASE_E + west, BASE_N + south, BASE_E + east, BASE_N + north)


def comb_ring(west: float, south: float, teeth: int, *, vertical: bool) -> list[Point5179]:
    """300m 정사각형 자리의 빗 모양 고리. 가로 빗과 세로 빗을 엇갈리게 겹치면 잘게 나뉜다."""
    size, base, pitch = 300.0, 15.0, 300.0 / teeth
    points = [(0.0, 0.0), (size, 0.0), (size, base)]
    for index in range(teeth - 1, -1, -1):
        left, right = index * pitch, (index + 0.5) * pitch
        points += [(right, base), (right, size), (left, size), (left, base)]
    if vertical:  # 90도 돌린다
        points = [(size - y, x) for x, y in points]
    ring = [(BASE_E + west + x, BASE_N + south + y) for x, y in points]
    return [*ring, ring[0]]


def conditions(**values: Any) -> DevelopmentConditions:
    return DevelopmentConditions.model_validate({"development_type": "housing", **values})


def shape(polygon: Polygon) -> ZoneShape:
    return ZoneShape(
        polygon=polygon,
        area_m2=float(polygon.area),
        perimeter_m=float(polygon.length),
        center=(129.2, 35.8),
        bounds=(129.19, 35.79, 129.21, 35.81),
    )


def zone_input(polygon: Polygon, name: str = ZONE_NAME, **values: Any) -> ZoneInput:
    return ZoneInput(name=name, shape=shape(polygon), conditions=conditions(**values))


def analyze(
    context: ZoneContext,
    *zones: Polygon | ZoneInput,
    buffer_m: int = 500,
    language: Language = "ko",
) -> AlternativeAnalysis:
    """EPSG:5179의 구역들을 대안으로 분석한다. 도형만 주면 조건은 주택이다."""
    inputs = [zone if isinstance(zone, ZoneInput) else zone_input(zone) for zone in zones]
    return analyze_shapes(
        inputs,
        name="시험 대안",
        buffer_m=buffer_m,
        context=context,
        now=NOW,
        language=language,
    )


def analyze_as_zone(
    context: ZoneContext, zone: ZoneInput, *, buffer_m: int = 500, language: Language = "ko"
) -> ZoneAnalysis:
    """같은 도형과 조건의 구역 분석."""
    return analyze_shape(
        zone.shape,
        name=zone.name,
        buffer_m=buffer_m,
        conditions=zone.conditions,
        context=context,
        now=NOW,
        language=language,
    )


def zone_body(
    shell: Sequence[Point5179], *holes: Sequence[Point5179], name: str = ZONE_NAME, **values: Any
) -> dict[str, Any]:
    """요청의 `zones`에 넣는 구역 하나."""
    return {
        "name": name,
        "geometry": polygon_geometry(shell, *holes).model_dump(mode="json"),
        "conditions": {"development_type": "housing", **values},
    }


def alternative_request(
    *zones: dict[str, Any], buffer_m: int = 500, name: str = "시험 대안"
) -> AlternativeRequest:
    return AlternativeRequest.model_validate(
        {"name": name, "buffer_m": buffer_m, "zones": list(zones)}
    )


def analyze_request(
    context: ZoneContext,
    *zones: dict[str, Any],
    buffer_m: int = 500,
    language: Language = "ko",
) -> AlternativeAnalysis:
    return analyze_alternative(
        alternative_request(*zones, buffer_m=buffer_m), context, NOW, language
    )


def zone_request_of(body: dict[str, Any], *, buffer_m: int = 500) -> ZoneRequest:
    """`zone_body`와 같은 구역의 구역 분석 요청."""
    return ZoneRequest.model_validate({**body, "buffer_m": buffer_m})


def analyze_zone_body(
    context: ZoneContext, body: dict[str, Any], *, buffer_m: int = 500, language: Language = "ko"
) -> ZoneAnalysis:
    return analyze_zone(zone_request_of(body, buffer_m=buffer_m), context, NOW, language)

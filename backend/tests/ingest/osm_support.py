"""OSM 수집 시험용 도우미.

만들어 쓰는 자료는 모두 시험용 가짜다. 좌표는 경주 주변의 단순한 사각형과 직선이며 실제 지형과
관계가 없다. 하천 이름 세 개(형산강·남천·북천)는 품질 검사가 요구하는 값이라 가짜 선에 붙였다.
실제 서버에는 접속하지 않는다.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from tests.data_support import FakeClock

# 지시서가 정한 질의문. 구현에서 가져오지 않고 그대로 적어 계약을 고정한다.
BOUNDARY_QUERY = "[out:json][timeout:90];relation(7740688);out geom;"
WATERWAYS_QUERY = (
    "[out:json][timeout:150][bbox:35.58,128.92,36.13,129.58];"
    'way["waterway"~"^(river|stream|canal)$"];out geom;'
)
BOUNDARY_TIME = "2026-12-18T14:36:33Z"
WATERWAYS_TIME = "2026-12-18T14:33:25Z"
RELATION_ID = 7740688

# 면적이 약 1,400㎢인 사각형(경도, 위도). 품질 검사 기준 1,350–1,450㎢ 안에 든다.
WEST, SOUTH, EAST, NORTH = 129.02, 35.65, 129.42, 36.0

Point = tuple[float, float]


def rectangle_ways(
    west: float = WEST, south: float = SOUTH, east: float = EAST, north: float = NORTH
) -> list[list[Point]]:
    """사각형을 네 개의 선으로 나눈 것. 순서와 방향이 섞여 있다(이어 붙이는 규칙 확인용)."""
    sw, se, ne, nw = (west, south), (east, south), (east, north), (west, north)
    return [[sw, se], [ne, se], [ne, nw], [sw, nw]]


def way_member(ref: int, points: Sequence[Point], role: str = "outer") -> dict[str, Any]:
    return {
        "type": "way",
        "ref": ref,
        "role": role,
        "geometry": [{"lat": lat, "lon": lon} for lon, lat in points],
    }


def boundary_members(ways: Sequence[Sequence[Point]] | None = None) -> list[dict[str, Any]]:
    chosen = rectangle_ways() if ways is None else ways
    members: list[dict[str, Any]] = [
        {"type": "node", "ref": 1, "role": "label", "lat": 35.8, "lon": 129.2}
    ]
    members.extend(way_member(100 + index, points) for index, points in enumerate(chosen))
    members.append({"type": "relation", "ref": 2, "role": "subarea"})
    return members


def relation_element(
    members: Sequence[Mapping[str, Any]] | None = None, *, relation_id: int = RELATION_ID
) -> dict[str, Any]:
    return {
        "type": "relation",
        "id": relation_id,
        "members": list(boundary_members() if members is None else members),
        "tags": {"boundary": "administrative", "admin_level": "6", "name": "시험용 시"},
    }


def overpass_json(
    elements: Sequence[Mapping[str, Any]],
    *,
    timestamp: str | None = BOUNDARY_TIME,
    remark: str | None = None,
) -> bytes:
    document: dict[str, Any] = {
        "version": 0.6,
        "generator": "Overpass API (시험용)",
        "osm3s": {} if timestamp is None else {"timestamp_osm_base": timestamp},
        "elements": list(elements),
    }
    if remark is not None:
        document["remark"] = remark
    return json.dumps(document, ensure_ascii=False).encode("utf-8")


def boundary_response(
    members: Sequence[Mapping[str, Any]] | None = None,
    *,
    timestamp: str | None = BOUNDARY_TIME,
) -> bytes:
    return overpass_json([relation_element(members)], timestamp=timestamp)


def way_element(
    osm_id: int,
    points: Sequence[Point],
    *,
    kind: str = "stream",
    name: str | None = None,
) -> dict[str, Any]:
    tags: dict[str, str] = {"waterway": kind}
    if name is not None:
        tags["name"] = name
    return {
        "type": "way",
        "id": osm_id,
        "geometry": [{"lat": lat, "lon": lon} for lon, lat in points],
        "tags": tags,
    }


def waterway_elements(count: int = 1_005) -> list[dict[str, Any]]:
    """경계 안의 짧은 직선 `count`개. 앞의 셋은 형산강(river)·남천·북천(stream)이다."""
    named = {0: ("river", "형산강"), 1: ("stream", "남천"), 2: ("stream", "북천")}
    kinds = ("river", "stream", "canal")
    elements: list[dict[str, Any]] = []
    for index in range(count):
        column, row = index % 45, index // 45
        lon = round(WEST + 0.01 + column * 0.008, 6)
        lat = round(SOUTH + 0.01 + (row % 30) * 0.01, 6)
        kind, name = named.get(index, (kinds[index % 3], None))
        points = [(lon, lat), (round(lon + 0.005, 6), round(lat + 0.001, 6))]
        elements.append(way_element(900_000 + index, points, kind=kind, name=name))
    return elements


def waterways_response(
    elements: Sequence[Mapping[str, Any]] | None = None,
    *,
    timestamp: str | None = WATERWAYS_TIME,
) -> bytes:
    return overpass_json(waterway_elements() if elements is None else elements, timestamp=timestamp)


class FakeOverpass:
    """Overpass API를 흉내 내는 가짜 서버. 요청을 기록하고 질의 종류에 맞는 응답을 돌려준다."""

    def __init__(
        self,
        clock: FakeClock,
        *,
        boundary: bytes | None = None,
        waterways: bytes | None = None,
    ) -> None:
        self.clock = clock
        self.boundary = boundary_response() if boundary is None else boundary
        self.waterways = waterways_response() if waterways is None else waterways
        self.queries: list[str] = []
        self.starts: list[float] = []
        # 앞쪽 요청부터 차례로 쓰는 응답 상태. 200이면 평소대로 응답한다.
        self.statuses: list[int] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "overpass-api.de", f"예상하지 못한 요청: {request.url}"
        assert request.url.path == "/api/interpreter"
        query = request.url.params["data"]
        self.queries.append(query)
        self.starts.append(self.clock.now)
        self.clock.now += 0.5
        if self.statuses:
            status = self.statuses.pop(0)
            if status != 200:
                return httpx.Response(status, content=b"")
        if query == BOUNDARY_QUERY:
            return httpx.Response(200, content=self.boundary)
        if query == WATERWAYS_QUERY:
            return httpx.Response(200, content=self.waterways)
        raise AssertionError(f"알 수 없는 질의: {query}")

"""Overpass API 질의와 응답 읽기(`osm_gyeongju`).

응답은 신뢰하지 않는다. JSON이 아니거나 `remark`(서버가 질의를 끝내지 못했다는 알림, HTTP 200으로
온다)가 있으면 거부하고, 경계선이 닫힌 다각형을 이루지 않으면 실패로 처리한다.
"""

import json
import re
from datetime import datetime
from typing import Any, Final
from urllib.parse import quote

import shapely
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from chigis import region
from chigis.ingest.errors import InvalidDownloadError
from chigis.ingest.osm_model import (
    COORDINATE_DECIMALS,
    WATERWAY_KINDS,
    OsmBoundary,
    OsmWaterway,
    OsmWaterways,
    SourceStamp,
)

OVERPASS_ENDPOINT: Final = "https://overpass-api.de/api/interpreter"
BOUNDARY_MAX_BYTES: Final = 5 * 1024 * 1024
WATERWAYS_MAX_BYTES: Final = 30 * 1024 * 1024

_TIMESTAMP_RE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_REMARK_LIMIT: Final = 200
# 경계선을 다각형으로 만든 뒤, 모든 선이 다각형의 테두리에 쓰였는지 볼 때 허용하는 길이(도).
_UNUSED_LINE_TOLERANCE: Final = 1e-9


def boundary_query() -> str:
    """지금 도시의 행정경계를 요청하는 질의."""
    relation = region.current().osm.boundary_relation_id
    return f"[out:json][timeout:90];relation({relation});out geom;"


def waterways_query() -> str:
    """지금 도시의 범위에 있는 하천 선을 요청하는 질의."""
    box = region.current().osm.waterway_bbox
    return (
        f"[out:json][timeout:150][bbox:{box.south},{box.west},{box.north},{box.east}];"
        'way["waterway"~"^(river|stream|canal)$"];out geom;'
    )


def query_url(query: str) -> str:
    """`?data=<URL 인코딩한 질의>` 형태의 GET 주소. 지금의 요청기가 GET만 지원한다."""
    return f"{OVERPASS_ENDPOINT}?data={quote(query, safe='')}"


def valid_timestamp(text: object) -> bool:
    if not isinstance(text, str) or _TIMESTAMP_RE.fullmatch(text) is None:
        return False
    try:
        datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _shorten(text: object) -> str:
    one_line = " ".join(str(text).split())
    return one_line if len(one_line) <= _REMARK_LIMIT else one_line[:_REMARK_LIMIT] + "…"


def _load(data: bytes, label: str) -> tuple[list[dict[str, Any]], str]:
    """응답 JSON에서 요소 목록과 자료 시점을 꺼낸다."""
    try:
        document = json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise InvalidDownloadError(f"{label} 응답이 올바른 JSON이 아닙니다.") from exc
    if not isinstance(document, dict):
        raise InvalidDownloadError(f"{label} 응답의 최상위가 JSON 객체가 아닙니다.")
    remark = document.get("remark")
    if remark is not None:
        raise InvalidDownloadError(
            f"{label}: Overpass가 질의를 끝내지 못했다고 알렸습니다({_shorten(remark)}). "
            "받은 내용은 쓰지 않습니다."
        )
    osm3s = document.get("osm3s")
    timestamp = osm3s.get("timestamp_osm_base") if isinstance(osm3s, dict) else None
    if not isinstance(timestamp, str) or not valid_timestamp(timestamp):
        raise InvalidDownloadError(
            f"{label} 응답에 자료 시점(osm3s.timestamp_osm_base)이 없습니다."
        )
    elements = document.get("elements")
    if not isinstance(elements, list) or not all(isinstance(item, dict) for item in elements):
        raise InvalidDownloadError(f"{label} 응답의 elements가 올바르지 않습니다.")
    return elements, timestamp


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if abs(float(value)) != float("inf") and value == value else None


def rounded_points(points: object, label: str) -> list[tuple[float, float]]:
    """`[{lat, lon}, ...]`를 소수점 6자리로 반올림하고 이웃한 같은 점을 하나로 합친다."""
    if not isinstance(points, list):
        raise InvalidDownloadError(f"{label}의 좌표가 없습니다.")
    profile = region.current()
    (west, east), (south, north) = profile.checks.wide.lon, profile.checks.wide.lat
    result: list[tuple[float, float]] = []
    for entry in points:
        # 질의 범위 밖의 점은 서버가 null로 줄 수 있다. 선이 잘린 채 쓰이지 않도록 거부한다.
        lon = _number(entry.get("lon")) if isinstance(entry, dict) else None
        lat = _number(entry.get("lat")) if isinstance(entry, dict) else None
        if lon is None or lat is None:
            raise InvalidDownloadError(f"{label}에 좌표가 비어 있거나 숫자가 아닌 점이 있습니다.")
        if not (west <= lon <= east and south <= lat <= north):
            raise InvalidDownloadError(
                f"{label}에 {profile.names.short_ko} 주변 범위를 벗어난 좌표가 있습니다"
                f"(경도 {lon}, 위도 {lat})."
            )
        point = (round(lon, COORDINATE_DECIMALS), round(lat, COORDINATE_DECIMALS))
        if not result or result[-1] != point:
            result.append(point)
    return result


# --- 경계 --------------------------------------------------------------------------------------


def _outer_lines(members: object) -> list[LineString]:
    if not isinstance(members, list):
        raise InvalidDownloadError("경계 relation에 members가 없습니다.")
    lines: list[LineString] = []
    for member in members:
        if not isinstance(member, dict) or member.get("type") != "way":
            continue  # label(node)·subarea(relation)는 경계선이 아니다.
        role = member.get("role")
        if role != "outer":
            raise InvalidDownloadError(
                f"경계에 역할이 {role!r}인 선이 있어 처리하지 않습니다(outer만 지원합니다). "
                "구멍(inner)이나 알 수 없는 역할을 추측하지 않으므로 실패로 처리합니다."
            )
        points = rounded_points(member.get("geometry"), f"경계 선 {member.get('ref')}")
        if len(points) < 2:
            raise InvalidDownloadError(f"경계 선 {member.get('ref')}의 점이 2개 미만입니다.")
        lines.append(LineString(points))
    if not lines:
        raise InvalidDownloadError("경계 relation에 outer 선이 없습니다.")
    return lines


def polygon_from_outer_lines(lines: list[LineString]) -> MultiPolygon:
    """outer 선을 이어 다각형으로 만든다. 닫히지 않으면 InvalidDownloadError."""
    noded = unary_union(lines)
    polygons, cuts, dangles, invalid_rings = shapely.polygonize_full([noded])
    problems = [
        f"끊긴 끝 {len(getattr(dangles, 'geoms', []))}곳" if not dangles.is_empty else "",
        f"잘린 선 {len(getattr(cuts, 'geoms', []))}개" if not cuts.is_empty else "",
        f"잘못된 고리 {len(getattr(invalid_rings, 'geoms', []))}개"
        if not invalid_rings.is_empty
        else "",
    ]
    detail = ", ".join(item for item in problems if item)
    if detail or polygons.is_empty:
        raise InvalidDownloadError(
            "경계선이 이어지지 않아 닫힌 다각형을 만들 수 없습니다"
            + (f"({detail})." if detail else "(다각형 0개).")
        )
    faces = list(polygons.geoms)
    # 모든 선이 다각형의 테두리에 쓰였는지 확인한다(어디에도 쓰이지 않은 선을 조용히 버리지 않는다).
    edges = unary_union([face.boundary for face in faces])
    unused = noded.difference(edges)
    if unused.length > _UNUSED_LINE_TOLERANCE:
        raise InvalidDownloadError(
            "경계선 가운데 다각형에 쓰이지 않은 선이 있어 실패로 처리합니다."
        )
    merged = unary_union(faces)
    parts: list[Polygon]
    if isinstance(merged, MultiPolygon):
        parts = list(merged.geoms)
    elif isinstance(merged, Polygon):
        parts = [merged]
    else:
        raise InvalidDownloadError("만든 경계가 면이 아닙니다.")
    result = MultiPolygon([orient(part, 1.0) for part in parts])
    if result.is_empty or not result.is_valid:
        raise InvalidDownloadError("만든 경계 다각형이 유효하지 않습니다.")
    return result


def parse_boundary(data: bytes, stamp_query: str, retrieved_at: datetime) -> OsmBoundary:
    elements, timestamp = _load(data, "경계")
    relations = [item for item in elements if item.get("type") == "relation"]
    if len(elements) != 1 or len(relations) != 1:
        raise InvalidDownloadError(
            f"경계 응답에 relation 1건이 있어야 하는데 {len(elements)}건입니다."
        )
    relation = relations[0]
    requested_id = region.current().osm.boundary_relation_id
    if relation.get("id") != requested_id:
        raise InvalidDownloadError(f"경계 응답의 relation 번호가 요청({requested_id})과 다릅니다.")
    tags = relation.get("tags")
    tags = tags if isinstance(tags, dict) else {}
    if tags.get("boundary") != "administrative" or tags.get("admin_level") != "6":
        raise InvalidDownloadError("경계 응답이 시·군·구(admin_level 6) 행정경계가 아닙니다.")
    name = tags.get("name")
    geometry = polygon_from_outer_lines(_outer_lines(relation.get("members")))
    stamp = SourceStamp(stamp_query, timestamp, retrieved_at)
    return OsmBoundary(
        osm_id=requested_id,
        name=name if isinstance(name, str) and name else None,
        geometry=geometry,
        stamp=stamp,
    )


# --- 하천 --------------------------------------------------------------------------------------


def parse_waterways(data: bytes, stamp_query: str, retrieved_at: datetime) -> OsmWaterways:
    elements, timestamp = _load(data, "하천")
    items: dict[int, OsmWaterway] = {}
    dropped = 0
    for element in elements:
        osm_id = element.get("id")
        if element.get("type") != "way" or isinstance(osm_id, bool) or not isinstance(osm_id, int):
            raise InvalidDownloadError("하천 응답에 way가 아니거나 번호가 없는 요소가 있습니다.")
        if osm_id in items:
            raise InvalidDownloadError(f"하천 응답에 같은 번호({osm_id})가 두 번 있습니다.")
        tags = element.get("tags")
        tags = tags if isinstance(tags, dict) else {}
        kind = tags.get("waterway")
        if kind not in WATERWAY_KINDS:
            raise InvalidDownloadError(f"하천 {osm_id}의 종류({kind!r})가 질의 조건과 다릅니다.")
        points = rounded_points(element.get("geometry"), f"하천 {osm_id}")
        if len(points) < 2:
            dropped += 1
            continue
        name = tags.get("name")
        items[osm_id] = OsmWaterway(
            osm_id=osm_id,
            kind=str(kind),
            name=name if isinstance(name, str) and name else None,
            geometry=LineString(points),
        )
    ordered = tuple(items[key] for key in sorted(items))
    return OsmWaterways(ordered, SourceStamp(stamp_query, timestamp, retrieved_at), dropped)

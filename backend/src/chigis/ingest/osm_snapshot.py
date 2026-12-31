"""저장소에 두는 OSM 스냅샷(`data/snapshots/osm_gyeongju/`)의 쓰기와 읽기.

경계는 GeoJSON, 하천은 gzip한 GeoJSON이며 좌표계는 EPSG:4326, 좌표는 소수점 6자리다. 두 파일의
최상위 `snapshot` 항목(GeoJSON 외부 멤버)에 자료 시점과 질의를 적고, 같은 내용을 사람이 읽는
`README.md`로도 만든다. 같은 자료는 언제 써도 같은 바이트가 된다(gzip 헤더에 시각·파일 이름 없음).
읽을 때도 서버 응답처럼 신뢰하지 않고 검사한다.
"""

import gzip
import io
import json
import zlib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, NoReturn

from shapely.geometry import LineString, MultiPolygon, Polygon

from chigis import region
from chigis.catalog.manifest import sha256_of
from chigis.ingest.errors import InvalidDownloadError, SnapshotError
from chigis.ingest.files import part_path
from chigis.ingest.osm_model import (
    OSM_ID,
    WATERWAY_KINDS,
    OsmBoundary,
    OsmData,
    OsmWaterway,
    OsmWaterways,
    SourceStamp,
)
from chigis.ingest.osm_overpass import OVERPASS_ENDPOINT, rounded_points, valid_timestamp

BOUNDARY_NAME: Final = "boundary.geojson"
WATERWAYS_NAME: Final = "waterways.geojson.gz"
README_NAME: Final = "README.md"
LICENSE: Final = "ODbL 1.0"
ATTRIBUTION: Final = "© OpenStreetMap contributors"
# 저장소 파일이지만, 풀었을 때 지나치게 커지는 파일은 읽지 않는다(2026-12-18 자료는 수 MB다).
MAX_BYTES = 100 * 1024 * 1024
_TIME_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"


def snapshot_folder(data_dir: Path) -> Path:
    return data_dir / "snapshots" / OSM_ID


def has_snapshot(folder: Path) -> bool:
    return (folder / BOUNDARY_NAME).is_file() and (folder / WATERWAYS_NAME).is_file()


def snapshot_digests(folder: Path) -> dict[str, str]:
    """manifest의 `inputs`에 넣는 값. 스냅샷이 바뀌면(git pull 등) 결과를 다시 만든다."""
    return {
        f"snapshots/{OSM_ID}/{name}": sha256_of(folder / name)
        for name in (BOUNDARY_NAME, WATERWAYS_NAME)
    }


# --- 쓰기 --------------------------------------------------------------------------------------


def _time_text(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(_TIME_FORMAT)


def _stamp_member(stamp: SourceStamp) -> dict[str, str]:
    return {
        "dataset_id": OSM_ID,
        "osm_base_timestamp": stamp.osm_base_timestamp,
        "retrieved_at": _time_text(stamp.retrieved_at),
        "query": stamp.query,
        "license": LICENSE,
        "attribution": ATTRIBUTION,
    }


def _compact(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _collection(member: dict[str, Any], features: list[dict[str, Any]]) -> bytes:
    """객체 하나를 한 줄에 쓴다. 저장소에서 바뀐 객체가 줄 단위로 보인다."""
    body = ",\n".join(_compact(feature) for feature in features)
    text = f'{{"type":"FeatureCollection","snapshot":{_compact(member)},"features":[\n{body}\n]}}\n'
    return text.encode("utf-8")


def _multipolygon_coordinates(geometry: MultiPolygon) -> list[list[list[list[float]]]]:
    return [
        [[[x, y] for x, y in ring.coords] for ring in (polygon.exterior, *polygon.interiors)]
        for polygon in geometry.geoms
    ]


def _boundary_bytes(boundary: OsmBoundary) -> bytes:
    feature = {
        "type": "Feature",
        "properties": {"osm_id": boundary.osm_id, "name": boundary.name},
        "geometry": {
            "type": "MultiPolygon",
            "coordinates": _multipolygon_coordinates(boundary.geometry),
        },
    }
    return _collection(_stamp_member(boundary.stamp), [feature])


def _waterway_bytes(waterways: OsmWaterways) -> bytes:
    features = [
        {
            "type": "Feature",
            "properties": {"osm_id": item.osm_id, "kind": item.kind, "name": item.name},
            "geometry": {
                "type": "LineString",
                "coordinates": [[x, y] for x, y in item.geometry.coords],
            },
        }
        for item in waterways.items
    ]
    member = {
        **_stamp_member(waterways.stamp),
        "dropped_degenerate": waterways.dropped_degenerate,
    }
    return _collection(member, features)


def _compress(data: bytes) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0) as stream:
        stream.write(data)
    return buffer.getvalue()


def render_readme(data: OsmData) -> str:
    """README.md의 내용. 자료와 스냅샷 파일이 같은 시점을 말하도록 코드가 만든다."""
    kinds = Counter(item.kind for item in data.waterways.items)
    by_kind = " · ".join(f"{kind} {kinds.get(kind, 0)}" for kind in WATERWAY_KINDS)
    boundary, waterways = data.boundary.stamp, data.waterways.stamp
    profile = region.current()
    city = profile.names.ko
    boundary_text = f"{city} 행정경계(relation {profile.osm.boundary_relation_id})"
    if profile.osm.boundary_includes_sea:
        boundary_text += ", 바다를 포함한다"
    lines = [
        f"# OpenStreetMap 스냅샷 — {city} 행정경계·하천 (`osm_gyeongju`)",
        "",
        "이 폴더의 두 파일은 Overpass API에서 받은 OpenStreetMap 자료를 저장소에 보관한 것이다.",
        "`chigis fetch`는 기본으로 이 스냅샷을 쓰고, `--force`일 때만 서버에서 새로 받아 바꾼다.",
        "이 파일들과 README는 수집기가 만든다. 직접 고치지 않는다.",
        "",
        f"- 출처: OpenStreetMap, Overpass API <{OVERPASS_ENDPOINT}>",
        "- 라이선스: Open Data Commons Open Database License (ODbL) 1.0",
        "  <https://opendatacommons.org/licenses/odbl/1-0/>",
        f"- 표기: {ATTRIBUTION}",
        "- 좌표계: EPSG:4326(경도, 위도), 소수점 6자리",
        "",
        "## 자료 시점",
        "",
        "| 파일 | 내용 | 자료 시점 (`osm3s.timestamp_osm_base`) | 받은 시각 (UTC) |",
        "|---|---|---|---|",
        f"| `{BOUNDARY_NAME}` | {boundary_text} "
        f"| {boundary.osm_base_timestamp} | {_time_text(boundary.retrieved_at)} |",
        f"| `{WATERWAYS_NAME}` | 하천 선 {len(data.waterways.items)}건({by_kind}) "
        f"| {waterways.osm_base_timestamp} | {_time_text(waterways.retrieved_at)} |",
        "",
        "## 추출 조건",
        "",
        f"- 경계: `{boundary.query}`",
        f"- 하천: `{waterways.query}`",
        "- 경계는 outer 역할의 선을 이어 MultiPolygon으로 만들었다. 닫히지 않으면 저장하지 않는다.",
        "- 하천은 way의 선을 그대로 썼다. 질의 범위에 걸치는 선은 범위 밖 부분까지 담긴다.",
        "- 유적·문화재 객체는 받지 않는다.",
        "",
    ]
    return "\n".join(lines)


def write_snapshot(folder: Path, data: OsmData) -> None:
    """세 파일을 `.part`로 모두 쓴 뒤 차례로 이름을 바꾼다. 쓰다가 실패하면 이전 파일이 남는다."""
    folder.mkdir(parents=True, exist_ok=True)
    contents = {
        BOUNDARY_NAME: _boundary_bytes(data.boundary),
        WATERWAYS_NAME: _compress(_waterway_bytes(data.waterways)),
        README_NAME: render_readme(data).encode("utf-8"),
    }
    parts = {name: part_path(folder / name) for name in contents}
    try:
        for name, content in contents.items():
            parts[name].write_bytes(content)
        for name, part in parts.items():
            part.replace(folder / name)
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)


# --- 읽기 --------------------------------------------------------------------------------------


def _fail(name: str, reason: str) -> NoReturn:
    raise SnapshotError(f"저장소의 스냅샷 파일 {name}이(가) 올바르지 않습니다: {reason}")


def _raw_bytes(path: Path) -> bytes:
    name = path.name
    try:
        if name.endswith(".gz"):
            with gzip.open(path, "rb") as stream:
                data = stream.read(MAX_BYTES + 1)
        else:
            with path.open("rb") as stream:
                data = stream.read(MAX_BYTES + 1)
    except (OSError, EOFError, zlib.error) as exc:
        _fail(name, f"읽을 수 없습니다({type(exc).__name__})")
    if len(data) > MAX_BYTES:
        _fail(name, "크기가 허용 범위를 넘습니다")
    return data


def _load_collection(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    name = path.name
    try:
        document = json.loads(_raw_bytes(path))
    except (ValueError, RecursionError):
        _fail(name, "JSON이 아닙니다")
    if not isinstance(document, dict) or document.get("type") != "FeatureCollection":
        _fail(name, "GeoJSON FeatureCollection이 아닙니다")
    member, features = document.get("snapshot"), document.get("features")
    if not isinstance(member, dict) or member.get("dataset_id") != OSM_ID:
        _fail(name, "snapshot 항목이 없거나 다른 데이터셋입니다")
    if not isinstance(features, list) or not all(
        isinstance(item, dict)
        and isinstance(item.get("properties"), dict)
        and isinstance(item.get("geometry"), dict)
        for item in features
    ):
        _fail(name, "features 형식이 올바르지 않습니다")
    return member, features


def _read_stamp(name: str, member: dict[str, Any]) -> SourceStamp:
    timestamp, retrieved, query = (
        member.get("osm_base_timestamp"),
        member.get("retrieved_at"),
        member.get("query"),
    )
    if not isinstance(timestamp, str) or not valid_timestamp(timestamp):
        _fail(name, "자료 시점(osm_base_timestamp)이 올바르지 않습니다")
    if not isinstance(retrieved, str) or not valid_timestamp(retrieved):
        _fail(name, "받은 시각(retrieved_at)이 올바르지 않습니다")
    if not isinstance(query, str) or not query:
        _fail(name, "질의(query)가 없습니다")
    moment = datetime.strptime(retrieved, _TIME_FORMAT).replace(tzinfo=UTC)
    return SourceStamp(query=query, osm_base_timestamp=timestamp, retrieved_at=moment)


def _points(name: str, coordinates: object, label: str) -> list[tuple[float, float]]:
    """`[[경도, 위도], ...]`를 서버 응답과 같은 규칙으로 읽는다."""
    if not isinstance(coordinates, list) or not all(
        isinstance(pair, list) and len(pair) == 2 for pair in coordinates
    ):
        _fail(name, f"{label}의 좌표 형식이 올바르지 않습니다")
    try:
        return rounded_points([{"lon": x, "lat": y} for x, y in coordinates], label)
    except InvalidDownloadError as exc:
        _fail(name, str(exc))


def _ring(name: str, coordinates: object) -> list[tuple[float, float]]:
    points = _points(name, coordinates, "경계 고리")
    if len(points) < 4 or points[0] != points[-1]:
        _fail(name, "닫히지 않았거나 점이 모자란 고리가 있습니다")
    return points


def _read_boundary(folder: Path) -> OsmBoundary:
    name = BOUNDARY_NAME
    member, features = _load_collection(folder / name)
    stamp = _read_stamp(name, member)
    if len(features) != 1:
        _fail(name, f"경계가 1건이어야 하는데 {len(features)}건입니다")
    properties, geometry = features[0]["properties"], features[0]["geometry"]
    relation = region.current().osm.boundary_relation_id
    if properties.get("osm_id") != relation:
        _fail(name, "경계의 osm_id가 다릅니다")
    title = properties.get("name")
    if title is not None and not isinstance(title, str):
        _fail(name, "경계의 name이 문자가 아닙니다")
    coordinates = geometry.get("coordinates")
    if (
        geometry.get("type") != "MultiPolygon"
        or not isinstance(coordinates, list)
        or not coordinates
        or not all(isinstance(rings, list) and rings for rings in coordinates)
    ):
        _fail(name, "MultiPolygon이 아닙니다")
    polygons = [
        Polygon(_ring(name, rings[0]), [_ring(name, ring) for ring in rings[1:]])
        for rings in coordinates
    ]
    boundary = MultiPolygon(polygons)
    if boundary.is_empty or not boundary.is_valid:
        _fail(name, "유효하지 않은 다각형입니다")
    return OsmBoundary(relation, title, boundary, stamp)


def _read_waterway(name: str, feature: dict[str, Any]) -> OsmWaterway:
    properties, geometry = feature["properties"], feature["geometry"]
    osm_id, kind, title = properties.get("osm_id"), properties.get("kind"), properties.get("name")
    if isinstance(osm_id, bool) or not isinstance(osm_id, int):
        _fail(name, "osm_id가 정수가 아닌 선이 있습니다")
    if kind not in WATERWAY_KINDS:
        _fail(name, f"선 {osm_id}의 kind가 올바르지 않습니다")
    if title is not None and (not isinstance(title, str) or not title):
        _fail(name, f"선 {osm_id}의 name이 올바르지 않습니다")
    if geometry.get("type") != "LineString":
        _fail(name, f"선 {osm_id}이(가) LineString이 아닙니다")
    points = _points(name, geometry.get("coordinates"), f"선 {osm_id}")
    if len(points) < 2:
        _fail(name, f"선 {osm_id}의 점이 2개 미만입니다")
    return OsmWaterway(osm_id, str(kind), title, LineString(points))


def _read_waterways(folder: Path) -> OsmWaterways:
    name = WATERWAYS_NAME
    member, features = _load_collection(folder / name)
    stamp = _read_stamp(name, member)
    dropped = member.get("dropped_degenerate")
    if isinstance(dropped, bool) or not isinstance(dropped, int) or dropped < 0:
        _fail(name, "dropped_degenerate가 올바르지 않습니다")
    items = sorted(
        (_read_waterway(name, feature) for feature in features), key=lambda item: item.osm_id
    )
    if len({item.osm_id for item in items}) != len(items):
        _fail(name, "같은 osm_id가 두 번 있습니다")
    return OsmWaterways(tuple(items), stamp, dropped)


def read_snapshot(folder: Path) -> OsmData:
    """스냅샷을 읽는다. 없으면 새로 받는 방법을, 틀렸으면 어느 파일이 왜 틀렸는지 알린다."""
    if not has_snapshot(folder):
        raise SnapshotError(
            f"저장소에 OSM 스냅샷({folder})이 없습니다. 저장소를 다시 받거나, "
            f"`chigis fetch --only {OSM_ID} --force`로 서버에서 새로 받으세요."
        )
    return OsmData(boundary=_read_boundary(folder), waterways=_read_waterways(folder))

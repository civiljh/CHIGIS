"""`python -m chigis.address.snapshot <주소 ZIP> <상가 ZIP> <도로 JSON> [--out 폴더]`

손으로 받아 둔 원본 세 개(주소 한글 전체분 ZIP, 상가정보 ZIP, Overpass 도로·번지 JSON)에서
경주시 스냅샷 세 폴더를 만든다. 경주시 경계 밖의 상가 자리와 번지, 경계와 만나지 않는 도로 조각(이웃
도시의 같은 이름 도로)은 뺀다. 원본은 밖에서 온 것이라 크기와 형식을 확인하며, 틀리면 까닭을 알리고
기존 스냅샷을 그대로 둔다. 인터넷에 요청하지 않는다. 경주시 경계는 OSM 스냅샷의 것을 쓴다.
"""

import argparse
import contextlib
import csv
import io
import json
import re
import statistics
import sys
import zipfile
import zlib
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO, Any, Final, NoReturn

import shapely
from pydantic import ValidationError
from shapely.geometry.base import BaseGeometry

from chigis.address import snapshot_files as files
from chigis.address.records import (
    AddressRow,
    BuildingRow,
    HouseRow,
    Key,
    LotRow,
    Names,
    RoadLine,
)
from chigis.catalog.manifest import sha256_of
from chigis.catalog.models import DatasetRecord
from chigis.catalog.store import CatalogError, catalog_path, load_catalog
from chigis.config import Settings
from chigis.ingest.errors import SnapshotError
from chigis.ingest.files import part_path
from chigis.ingest.osm_snapshot import read_snapshot
from chigis.ingest.osm_snapshot import snapshot_folder as osm_snapshot_folder

PROG: Final = "python -m chigis.address.snapshot"
CITY_CODE: Final = "47130"
_MEMBER_SUFFIX: Final = "gyeongbuk.txt"
_JUSO_COLUMNS: Final = 24
_JIBUN_COLUMNS: Final = 14
_SHOP_COLUMNS: Final = ("도로명코드", "건물본번지", "건물부번지", "경도", "위도")
_MAX_TEXT_BYTES: Final = 500 * 1024 * 1024
_MAX_CSV_BYTES: Final = 1024 * 1024 * 1024
_MAX_JSON_BYTES: Final = 200 * 1024 * 1024
_HOUSE_NUMBER: Final = re.compile(r"\s*(\d+)(?:-(\d+))?\s*")
_NUMBER: Final = re.compile(r"[0-9]{1,9}")

_COLUMN_TEXT: Final = {
    "road_code": "도로명코드(12자리)",
    "underground": "지하여부(0 지상, 1 지하, 2 공중)",
    "main": "건물본번",
    "sub": "건물부번(없으면 0)",
    "town_code": "법정동코드(10자리)",
    "mountain": "산 여부",
    "lot_main": "지번 본번",
    "lot_sub": "지번 부번(없으면 0)",
    "postal_code": "우편번호",
    "building_name": "건축물대장 건물명, 없으면 시군구 건물명",
    "lon": "경도(WGS84, 소수 6자리)",
    "lat": "위도(WGS84, 소수 6자리)",
    "shops": "좌표의 중앙값을 낸 가게 수",
}


class SnapshotBuildError(Exception):
    """원본이나 저장 위치를 쓸 수 없다. 메시지는 사용자에게 보여 줄 수 있는 한국어다."""


class SnapshotPartlyWrittenError(SnapshotBuildError):
    """파일을 바꾸다가 멈췄다. 일부만 새것일 수 있어 '그대로'라고 말할 수 없다."""


@dataclass(frozen=True)
class _Juso:
    addresses: list[AddressRow]
    lots: list[LotRow]
    names: Names


@dataclass(frozen=True)
class _Roads:
    lines: list[RoadLine]
    houses: list[HouseRow]
    timestamp: str
    dropped_lines: int
    dropped_houses: int


@dataclass(frozen=True)
class _Input:
    """원본 파일 하나. README에 적는다."""

    name: str
    size: int
    sha256: str
    retrieved_at: datetime
    """파일의 수정 시각(내려받은 시각)."""


@dataclass(frozen=True)
class SnapshotReport:
    counts: dict[str, int]
    dropped: dict[str, int]
    files: list[tuple[str, int, str]]
    """(out 폴더 기준 경로, 크기, sha256)."""


def _fail(what: str, reason: str) -> NoReturn:
    raise SnapshotBuildError(f"{what}: {reason}")


def _input(path: Path, what: str) -> _Input:
    try:
        status = path.stat()
        return _Input(
            path.name,
            status.st_size,
            sha256_of(path),
            datetime.fromtimestamp(status.st_mtime, UTC).replace(microsecond=0),
        )
    except OSError as error:
        _fail(what, f"파일을 읽을 수 없습니다({error.strerror or type(error).__name__}).")


# --- ZIP ---------------------------------------------------------------------------------------


def _members(archive: zipfile.ZipFile) -> Iterator[tuple[str, zipfile.ZipInfo]]:
    """ZIP 안의 이름. 한글 이름이 UTF-8 표시 없이 CP949로 들어 있는 경우가 있다."""
    for info in archive.infolist():
        name = info.filename
        if not info.flag_bits & 0x800:
            with contextlib.suppress(UnicodeError):
                name = name.encode("cp437").decode("cp949")
        yield name, info


def _checked(info: zipfile.ZipInfo, what: str, limit: int) -> zipfile.ZipInfo:
    if info.flag_bits & 0x1:
        _fail(what, "암호가 걸린 ZIP은 읽을 수 없습니다.")
    if info.file_size > limit:
        _fail(what, "파일이 허용 크기보다 큽니다.")
    return info


def _juso_member(archive: zipfile.ZipFile, prefix: str) -> zipfile.ZipInfo:
    found = [
        info
        for name, info in _members(archive)
        if name.endswith(_MEMBER_SUFFIX) and PurePosixPath(name).name.startswith(prefix)
    ]
    if len(found) != 1:
        _fail("주소 ZIP", f"{prefix}_{_MEMBER_SUFFIX}이 하나 있어야 합니다(지금 {len(found)}개).")
    return _checked(found[0], "주소 ZIP", _MAX_TEXT_BYTES)


def _bars(stream: IO[bytes], what: str, columns: int) -> Iterator[list[str]]:
    """CP949, `|`로 나눈 줄. 열의 수가 다르면 멈춘다."""
    text = io.TextIOWrapper(stream, encoding="cp949", newline="")
    try:
        for number, line in enumerate(text, start=1):
            cells = line.rstrip("\r\n").split("|")
            if len(cells) != columns:
                _fail(what, f"{number}번째 줄의 열이 {columns}개가 아닙니다({len(cells)}개).")
            yield cells
    except UnicodeDecodeError:
        _fail(what, "CP949로 읽을 수 없습니다.")


def _int(value: str, what: str) -> int:
    if not _NUMBER.fullmatch(value):
        _fail(what, "번호 칸에 0 이상의 정수가 아닌 값이 있습니다.")
    return int(value)


def _code(value: str, length: int, what: str) -> str:
    if len(value) != length or not (value.isascii() and value.isdigit()):
        _fail(what, f"{length}자리 코드가 아닌 값이 있습니다.")
    return value


def read_juso(path: Path) -> _Juso:
    """`rnaddrkor_gyeongbuk.txt`(주소)와 `jibun_rnaddrkor_gyeongbuk.txt`(관련 지번)의 경주시 줄."""
    what = "주소 ZIP"
    addresses: list[AddressRow] = []
    ids: dict[str, Key] = {}
    roads: dict[str, str] = {}
    towns: dict[str, tuple[str, str]] = {}
    lots: set[LotRow] = set()
    with zipfile.ZipFile(path) as archive:
        with archive.open(_juso_member(archive, "rnaddrkor")) as stream:
            for r in _bars(stream, what, _JUSO_COLUMNS):
                if r[9][:5] != CITY_CODE:
                    continue
                key = Key(
                    _code(r[9], 12, what), _int(r[11], what), _int(r[12], what), _int(r[13], what)
                )
                town = _code(r[1], 10, what)
                roads[key.road_code] = r[10]
                towns[town] = (r[4], r[5])
                ids[r[0]] = key
                building = (r[22] or r[21]).strip()
                lot = (_int(r[6], what), _int(r[7], what), _int(r[8], what))
                addresses.append(AddressRow(*key, town, *lot, r[16], building))
        with archive.open(_juso_member(archive, "jibun_rnaddrkor")) as stream:
            for r in _bars(stream, what, _JIBUN_COLUMNS):
                found = ids.get(r[0])
                if found is None:
                    continue
                town = _code(r[1], 10, what)
                towns.setdefault(town, (r[4], r[5]))
                lot = (_int(r[6], what), _int(r[7], what), _int(r[8], what))
                lots.add(LotRow(*found, town, *lot))
    if not addresses:
        _fail(what, "경주시(47130) 주소가 없습니다.")
    addresses.sort(key=lambda row: row.key)
    if len({row.key for row in addresses}) != len(addresses):
        _fail(what, "같은 도로명주소(도로명코드·지하·본번·부번)가 두 번 있습니다.")
    if len(set(roads.values())) != len(roads):
        _fail(what, "같은 도로명이 두 도로명코드에 있습니다.")
    return _Juso(addresses, sorted(lots), Names(roads, towns))


def _shop_member(archive: zipfile.ZipFile) -> zipfile.ZipInfo:
    found = [
        info
        for name, info in _members(archive)
        if name.lower().endswith(".csv") and ("경북" in name or "경상북도" in name)
    ]
    if len(found) != 1:
        _fail("상가 ZIP", f"경상북도 CSV가 하나 있어야 합니다(지금 {len(found)}개).")
    return _checked(found[0], "상가 ZIP", _MAX_CSV_BYTES)


def _shop_points(path: Path, known: set[Key]) -> dict[Key, list[tuple[float, float]]]:
    """주소 목록에 있는 건물의 가게 좌표."""
    what = "상가 ZIP"
    points: dict[Key, list[tuple[float, float]]] = defaultdict(list)
    with zipfile.ZipFile(path) as archive, archive.open(_shop_member(archive)) as stream:
        reader = csv.DictReader(io.TextIOWrapper(stream, "utf-8-sig", newline=""))
        missing = [c for c in _SHOP_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            _fail(what, f"열이 없습니다: {', '.join(missing)}")
        try:
            for row in reader:
                code = row["도로명코드"] or ""
                if code[:5] != CITY_CODE:
                    continue
                main = _int(row["건물본번지"] or "0", what)
                sub = _int(row["건물부번지"] or "0", what)
                for level in (0, 1):
                    key = Key(code, level, main, sub)
                    if key in known:
                        points[key].append((float(row["경도"]), float(row["위도"])))
                        break
        except UnicodeDecodeError:
            _fail(what, "UTF-8이 아닙니다.")
        except (csv.Error, ValueError, TypeError):
            _fail(what, "좌표나 번호의 형식이 올바르지 않습니다.")
    return points


def read_buildings(
    path: Path, known: set[Key], city: BaseGeometry
) -> tuple[list[BuildingRow], int]:
    """(주소마다 가게 좌표의 중앙값, 시 밖이라 뺀 수)."""
    built = [
        BuildingRow(
            *key,
            round(statistics.median(p[0] for p in found), 6),
            round(statistics.median(p[1] for p in found), 6),
            len(found),
        )
        for key, found in sorted(_shop_points(path, known).items())
    ]
    inside = [row for row in built if shapely.contains_xy(city, row.lon, row.lat)]
    return inside, len(built) - len(inside)


# --- Overpass JSON -----------------------------------------------------------------------------


def _elements(path: Path) -> tuple[list[dict[str, Any]], str]:
    what = "도로 JSON"
    try:
        with path.open("rb") as stream:
            content = stream.read(_MAX_JSON_BYTES + 1)
        if len(content) > _MAX_JSON_BYTES:
            _fail(what, "파일이 허용 크기보다 큽니다.")
        document = json.loads(content)
        elements = document["elements"]
        timestamp = document["osm3s"]["timestamp_osm_base"]
    except OSError as error:
        _fail(what, f"파일을 읽을 수 없습니다({error.strerror or type(error).__name__}).")
    except (ValueError, RecursionError, KeyError, TypeError):
        _fail(what, "Overpass 응답(JSON)의 형식이 아닙니다.")
    if not isinstance(elements, list) or not isinstance(timestamp, str):
        _fail(what, "Overpass 응답(JSON)의 형식이 아닙니다.")
    return elements, timestamp


def _position(element: Mapping[str, Any]) -> tuple[float, float]:
    """번지 객체의 자리: 점은 그 점, 선·면은 무게중심, 도형이 없으면 범위의 가운데."""
    if element["type"] == "node":
        return float(element["lon"]), float(element["lat"])
    if "geometry" in element:
        xy = [(float(q["lon"]), float(q["lat"])) for q in element["geometry"]]
        shape = shapely.Polygon(xy) if len(xy) > 3 else shapely.LineString(xy)
        return shape.centroid.x, shape.centroid.y
    bounds = element["bounds"]
    return (
        (float(bounds["minlon"]) + float(bounds["maxlon"])) / 2,
        (float(bounds["minlat"]) + float(bounds["maxlat"])) / 2,
    )


def read_roads(path: Path, names: Mapping[str, str], city: BaseGeometry) -> _Roads:
    """주소 목록의 도로명과 이름이 같은 도로의 선과, 그 도로의 번지가 적힌 객체의 자리."""
    code = {name: road_code for road_code, name in names.items()}
    elements, timestamp = _elements(path)
    lines: list[RoadLine] = []
    houses: list[HouseRow] = []
    dropped_lines = dropped_houses = 0
    try:
        for element in elements:
            tags = element.get("tags", {})
            street, number = tags.get("addr:street"), tags.get("addr:housenumber")
            if element["type"] == "way" and "highway" in tags and tags.get("name") in code:
                points = [(float(p["lon"]), float(p["lat"])) for p in element["geometry"]]
                if not city.intersects(shapely.LineString(points)):
                    dropped_lines += 1
                    continue
                coords = [(round(x, 6), round(y, 6)) for x, y in points]
                lines.append(RoadLine(int(element["id"]), tags["name"], coords))
            matched = _HOUSE_NUMBER.fullmatch(number or "")
            if matched and street in code and tags.get("addr:city") in (None, "경주시"):
                lon, lat = _position(element)
                if not shapely.contains_xy(city, lon, lat):
                    dropped_houses += 1
                    continue
                houses.append(
                    HouseRow(
                        code[street],
                        int(matched[1]),
                        int(matched[2] or 0),
                        round(lon, 6),
                        round(lat, 6),
                    )
                )
    except (KeyError, TypeError, ValueError, AttributeError, shapely.errors.GEOSException):
        _fail("도로 JSON", "객체의 형식이 올바르지 않습니다.")
    if not lines:
        _fail("도로 JSON", "주소 목록의 도로명과 이름이 같은 도로가 없습니다.")
    lines.sort(key=lambda line: (line.osm_id, line.name, line.coords))
    return _Roads(lines, sorted(houses), timestamp, dropped_lines, dropped_houses)


# --- README ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Folder:
    record: DatasetRecord
    basis_date: str
    source: str
    conditions: Sequence[str]
    tables: Sequence[tuple[str, str, str]]
    """(파일, 건수 설명, 열 설명)."""
    origin: _Input


def _columns(row_type: type) -> str:
    fields: tuple[str, ...] = row_type._fields  # type: ignore[attr-defined]
    return ", ".join(f"`{name}` {_COLUMN_TEXT[name]}" for name in fields)


def _readme(folder: _Folder) -> str:
    record, origin = folder.record, folder.origin
    attribution = ", ".join(record.attribution or [])
    lines = [
        f"# {record.title} — `{record.dataset_id}`",
        "",
        "`chigis fetch`가 이 폴더의 파일을 검사해 `data/raw/`에 옮긴다. "
        "원본은 자동으로 받지 않는다.",
        "이 파일들과 README는 `uv run python -m chigis.address.snapshot`이 만든다. "
        "직접 고치지 않는다.",
        "",
        f"- 출처: {folder.source}",
        f"- 출처 주소: <{record.source_url}>",
        f"- 이용 조건: {record.license}",
        f"- 표기: {attribution}",
        f"- 자료 기준일: {folder.basis_date}",
        f"- 원본 파일: `{origin.name}`, {origin.size:,}바이트, sha256 `{origin.sha256}`",
        files.retrieved_line(origin.retrieved_at),
        "",
        "## 추출 조건",
        "",
        *(f"- {condition}" for condition in folder.conditions),
        "",
        "## 파일과 열",
        "",
    ]
    lines += [f"- `{name}` ({count}): {columns}" for name, count, columns in folder.tables]
    return "\n".join(lines) + "\n"


def _data_month(name: str, member: zipfile.ZipInfo) -> str:
    """파일 이름의 'YYYYMM'이나 'YYMM'에서 자료의 달. 없으면 ZIP 안 파일의 날짜를 적는다."""
    year, month, day = member.date_time[:3]
    inside = f"ZIP 안 파일의 날짜 {year:04d}-{month:02d}-{day:02d}"
    found = re.search(r"(20\d{2})(0[1-9]|1[0-2])", name) or re.search(
        r"_(\d{2})(0[1-9]|1[0-2])\.", name
    )
    if found is None:
        return f"파일 이름에서 알 수 없다({inside})"
    full = found[1] if len(found[1]) == 4 else f"20{found[1]}"
    return f"{full}년 {int(found[2])}월 자료({inside})"


def _catalog(data_dir: Path) -> dict[str, DatasetRecord]:
    try:
        records = {r.dataset_id: r for r in load_catalog(catalog_path(data_dir))}
    except CatalogError as exc:
        raise SnapshotBuildError(str(exc)) from exc
    missing = [d for d in files.FILES if d not in records]
    if missing:
        raise SnapshotBuildError(f"카탈로그에 없는 데이터셋: {', '.join(missing)}")
    return records


# --- 만들기 ------------------------------------------------------------------------------------


def _city(data_dir: Path) -> BaseGeometry:
    try:
        geometry = read_snapshot(osm_snapshot_folder(data_dir)).boundary.geometry
    except SnapshotError as exc:
        raise SnapshotBuildError(f"경주시 경계(OSM 스냅샷)를 읽을 수 없습니다: {exc}") from exc
    shapely.prepare(geometry)
    return geometry


def _write(out: Path, contents: Mapping[str, bytes]) -> list[tuple[str, int, str]]:
    """모든 파일을 임시 이름으로 쓴 뒤에 차례로 바꾼다. 실패하면 있던 파일은 그대로다."""
    parts: dict[str, Path] = {}
    replaced = 0
    try:
        for relative, content in contents.items():
            target = out / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            parts[relative] = part_path(target)
            parts[relative].write_bytes(content)
        for relative, part in parts.items():
            part.replace(out / relative)
            replaced += 1
    except OSError as error:
        reason = error.strerror or type(error).__name__
        if replaced:
            raise SnapshotPartlyWrittenError(
                f"스냅샷을 바꾸다가 멈췄습니다({reason}). 일부 파일만 새것일 수 있으니 "
                "명령을 다시 실행하거나 git으로 되돌리세요."
            ) from error
        raise SnapshotBuildError(f"스냅샷을 저장할 수 없습니다({reason}).") from error
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)
    return [
        (relative, len(content), sha256_of(out / relative))
        for relative, content in contents.items()
        if not relative.endswith(files.README_NAME)
    ]


def build_snapshot(
    juso: Path, shops: Path, roads: Path, *, data_dir: Path, out: Path
) -> SnapshotReport:
    """원본 세 개로 `out/<dataset_id>/`의 파일과 README를 만든다. 모두 만든 뒤에만 쓴다."""
    catalog = _catalog(data_dir)
    city = _city(data_dir)
    inputs = {
        files.JUSO_ID: _input(juso, "주소 ZIP"),
        files.SBIZ_ID: _input(shops, "상가 ZIP"),
        files.ROADS_ID: _input(roads, "도로 JSON"),
    }
    try:
        address = read_juso(juso)
        buildings, outside_shops = read_buildings(
            shops, {row.key for row in address.addresses}, city
        )
        streets = read_roads(roads, address.names.roads, city)
        with zipfile.ZipFile(juso) as archive:
            juso_month = _data_month(juso.name, _juso_member(archive, "rnaddrkor"))
        with zipfile.ZipFile(shops) as archive:
            shop_member = _shop_member(archive)
        shop_month = _data_month(shop_member.filename, shop_member)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as error:
        raise SnapshotBuildError(f"ZIP을 풀 수 없습니다({type(error).__name__}).") from error
    except OSError as error:
        reason = error.strerror or type(error).__name__
        raise SnapshotBuildError(f"원본을 읽을 수 없습니다({reason}).") from error
    folders = [
        _Folder(
            catalog[files.JUSO_ID],
            juso_month,
            "행정안전부, 주소기반산업지원서비스(business.juso.go.kr)의 '도로명주소 한글' 전체분",
            [
                f"`rnaddrkor_gyeongbuk.txt`에서 도로명코드 앞 다섯 자리가 {CITY_CODE}(경주시)인 줄",
                "`jibun_rnaddrkor_gyeongbuk.txt`에서 위 주소의 관련 지번",
                "`names.json`은 그 주소들의 도로명코드·법정동코드와 이름(읍·면·동, 리)",
            ],
            [
                (files.ADDRESSES_NAME, f"{len(address.addresses):,}건", _columns(AddressRow)),
                (files.LOTS_NAME, f"{len(address.lots):,}건", _columns(LotRow)),
                (
                    files.NAMES_NAME,
                    f"도로 {len(address.names.roads):,}개, 법정동 {len(address.names.towns):,}개",
                    "`roads` 도로명코드 → 도로명, `towns` 법정동코드 → [읍·면·동, 리]",
                ),
            ],
            inputs[files.JUSO_ID],
        ),
        _Folder(
            catalog[files.SBIZ_ID],
            shop_month,
            "소상공인시장진흥공단 상가(상권)정보(공공데이터포털)",
            [
                f"경상북도 CSV에서 도로명코드 앞 다섯 자리가 {CITY_CODE}이고 주소 목록에 있는 건물",
                "건물(도로명코드·지하·본번·부번)마다 가게 좌표의 중앙값. 가게 이름은 담지 않는다",
                f"경주시 경계 밖의 {outside_shops:,}곳은 뺀다",
            ],
            [(files.BUILDINGS_NAME, f"{len(buildings):,}건", _columns(BuildingRow))],
            inputs[files.SBIZ_ID],
        ),
        _Folder(
            catalog[files.ROADS_ID],
            f"OpenStreetMap 자료 시점 {streets.timestamp}",
            "OpenStreetMap, Overpass API",
            [
                "주소 목록의 도로명과 이름이 같은 도로(highway)의 선. 경주시 경계와 만나지 않는 "
                f"{streets.dropped_lines:,}개는 뺀다",
                "`addr:housenumber`가 '12' 또는 '12-3'이고 `addr:street`가 그 도로명인 객체의 자리"
                f"(`addr:city`가 없거나 경주시). 경계 밖의 {streets.dropped_houses:,}곳은 뺀다",
                "좌표는 WGS84 소수 6자리",
            ],
            [
                (
                    files.ROADS_NAME,
                    f"{len(streets.lines):,}건",
                    "GeoJSON LineString, 속성 `osm_id`, `name`(도로명)",
                ),
                (files.HOUSES_NAME, f"{len(streets.houses):,}건", _columns(HouseRow)),
            ],
            inputs[files.ROADS_ID],
        ),
    ]
    contents = {
        f"{files.JUSO_ID}/{files.ADDRESSES_NAME}": files.csv_gz(
            AddressRow._fields, address.addresses
        ),
        f"{files.JUSO_ID}/{files.LOTS_NAME}": files.csv_gz(LotRow._fields, address.lots),
        f"{files.JUSO_ID}/{files.NAMES_NAME}": files.names_json(address.names),
        f"{files.SBIZ_ID}/{files.BUILDINGS_NAME}": files.csv_gz(BuildingRow._fields, buildings),
        f"{files.ROADS_ID}/{files.ROADS_NAME}": files.roads_geojson_gz(streets.lines),
        f"{files.ROADS_ID}/{files.HOUSES_NAME}": files.csv_gz(HouseRow._fields, streets.houses),
    }
    for folder in folders:
        name = f"{folder.record.dataset_id}/{files.README_NAME}"
        contents[name] = _readme(folder).encode("utf-8")
    written = _write(out, contents)
    counts = {
        "주소": len(address.addresses),
        "도로": len(address.names.roads),
        "동·리": len(address.names.towns),
        "관련 지번": len(address.lots),
        "건물 위치": len(buildings),
        "도로 조각": len(streets.lines),
        "OSM 번지": len(streets.houses),
    }
    dropped = {"상가": outside_shops, "도로": streets.dropped_lines, "번지": streets.dropped_houses}
    return SnapshotReport(counts, dropped, written)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=PROG,
        add_help=False,
        description=(
            "손으로 받아 둔 원본 세 개로 경주시 스냅샷(data/snapshots/의 세 폴더)을 만듭니다. "
            "인터넷에 요청하지 않습니다."
        ),
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    parser.add_argument("juso", type=Path, metavar="주소_ZIP", help="도로명주소 한글 전체분 ZIP")
    parser.add_argument("shops", type=Path, metavar="상가_ZIP", help="상가(상권)정보 ZIP")
    parser.add_argument("roads", type=Path, metavar="도로_JSON", help="Overpass 도로·번지 응답")
    parser.add_argument("--out", type=Path, metavar="폴더", help="기본값은 data/snapshots")
    args = parser.parse_args(argv)
    try:
        settings = Settings()
    except ValidationError:
        print(
            "설정 값이 올바르지 않습니다. 환경변수(CHIGIS_*) 또는 .env 파일을 확인하세요.",
            file=sys.stderr,
        )
        return 2
    out = args.out if args.out is not None else settings.data_dir / "snapshots"
    try:
        report = build_snapshot(
            args.juso, args.shops, args.roads, data_dir=settings.data_dir, out=out
        )
    except SnapshotBuildError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        if not isinstance(exc, SnapshotPartlyWrittenError):
            print("  기존 스냅샷은 그대로 둡니다.", file=sys.stderr)
        return 1
    print(", ".join(f"{name} {count:,}" for name, count in report.counts.items()))
    print("뺀 것: " + ", ".join(f"{name} {count:,}" for name, count in report.dropped.items()))
    for relative, size, digest in report.files:
        print(f"  {relative:45s} {size:>10,}  {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""`data/snapshots/`의 세 폴더와 `data/raw/`에 옮긴 같은 파일들의 형식, 읽기와 쓰기.

이용 조건이 달라 폴더를 셋으로 나눈다. 표는 gzip한 CSV, 도로는 gzip한 GeoJSON, 이름은 JSON이며
좌표는 EPSG:4326 소수 6자리다. 같은 내용은 언제 써도 같은 바이트가 된다(gzip의 시각은 0).
저장소의 파일도 밖에서 온 것처럼 검사하며, 틀리면 어느 파일이 왜 틀렸는지 알리고 멈춘다.
"""

import csv
import gzip
import io
import json
import math
import re
import zlib
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, NamedTuple, NoReturn

from chigis.address.records import (
    AddressRow,
    BuildingRow,
    HouseRow,
    LotRow,
    Names,
    RoadLine,
)
from chigis.catalog.manifest import sha256_of
from chigis.geo.crs import LAT_RANGE, LON_RANGE

JUSO_ID: Final = "juso_addresses"
SBIZ_ID: Final = "sbiz_building_points"
ROADS_ID: Final = "osm_roads"

ADDRESSES_NAME: Final = "addresses.csv.gz"
LOTS_NAME: Final = "lots.csv.gz"
NAMES_NAME: Final = "names.json"
BUILDINGS_NAME: Final = "buildings.csv.gz"
ROADS_NAME: Final = "roads.geojson.gz"
HOUSES_NAME: Final = "houses.csv.gz"
README_NAME: Final = "README.md"

FILES: Final[dict[str, tuple[str, ...]]] = {
    JUSO_ID: (ADDRESSES_NAME, LOTS_NAME, NAMES_NAME),
    SBIZ_ID: (BUILDINGS_NAME,),
    ROADS_ID: (ROADS_NAME, HOUSES_NAME),
}

# 원본을 받은 시각은 내용 파일(기준과 바이트까지 같아야 한다)에 넣을 수 없어 README에 적고,
# 수집이 그 줄을 읽는다.
RETRIEVED_PREFIX: Final = "- 원본을 받은 시각(UTC): "
_RETRIEVED_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"

# 풀었을 때의 크기 상한. 2026-12-24의 가장 큰 파일은 도로 GeoJSON이며 수 MB다.
MAX_BYTES: Final = 100 * 1024 * 1024

_NUMBER: Final = re.compile(r"[0-9]{1,9}")
_ROAD_CODE: Final = re.compile(r"[0-9]{12}")
_TOWN_CODE: Final = re.compile(r"[0-9]{10}")


class AddressFileError(Exception):
    """주소 자료 파일을 쓸 수 없다. 메시지는 사용자에게 보여 줄 수 있는 한국어다."""


def snapshot_folder(data_dir: Path, dataset_id: str) -> Path:
    return data_dir / "snapshots" / dataset_id


def has_snapshot(folder: Path, dataset_id: str) -> bool:
    return all((folder / name).is_file() for name in FILES[dataset_id])


def snapshot_digests(data_dir: Path, dataset_id: str) -> dict[str, str]:
    """manifest의 `inputs`에 넣는 값. 스냅샷이 바뀌면(git pull 등) 결과를 다시 만든다."""
    folder = snapshot_folder(data_dir, dataset_id)
    return {
        f"snapshots/{dataset_id}/{name}": sha256_of(folder / name) for name in FILES[dataset_id]
    }


def _fail(name: str, reason: str) -> NoReturn:
    raise AddressFileError(f"{name}이(가) 올바르지 않습니다: {reason}")


def read_bytes(path: Path) -> bytes:
    """파일 내용. `.gz`는 푼 내용이며 `MAX_BYTES`를 넘으면 읽지 않는다."""
    name = path.name
    try:
        opener: Callable[..., Any] = gzip.open if name.endswith(".gz") else open
        with opener(path, "rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    except (OSError, EOFError, zlib.error) as exc:
        _fail(name, f"읽을 수 없습니다({type(exc).__name__})")
    if len(data) > MAX_BYTES:
        _fail(name, "크기가 허용 범위를 넘습니다")
    return bytes(data)


# --- 표(CSV) -----------------------------------------------------------------------------------


def _text(value: str) -> str:
    return value


def _number(value: str) -> int:
    if not _NUMBER.fullmatch(value):
        raise ValueError("0 이상의 정수가 아닙니다")
    return int(value)


def _flag(value: str) -> int:
    if value not in ("0", "1"):
        raise ValueError("0이나 1이 아닙니다")
    return int(value)


def _level(value: str) -> int:
    """지하여부: 0 지상, 1 지하, 2 공중."""
    if value not in ("0", "1", "2"):
        raise ValueError("0, 1, 2가 아닙니다")
    return int(value)


def _code(pattern: re.Pattern[str]) -> Callable[[str], str]:
    def parse(value: str) -> str:
        if not pattern.fullmatch(value):
            raise ValueError("코드의 형식이 아닙니다")
        return value

    return parse


def _degrees(bounds: tuple[float, float]) -> Callable[[str], float]:
    def parse(value: str) -> float:
        number = float(value)
        if not (math.isfinite(number) and bounds[0] <= number <= bounds[1]):
            raise ValueError("경주 주변의 좌표가 아닙니다")
        return number

    return parse


_CONVERTERS: Final[dict[str, Callable[[str], object]]] = {
    "road_code": _code(_ROAD_CODE),
    "town_code": _code(_TOWN_CODE),
    "underground": _level,
    "mountain": _flag,
    "main": _number,
    "sub": _number,
    "lot_main": _number,
    "lot_sub": _number,
    "shops": _number,
    "postal_code": _text,
    "building_name": _text,
    "lon": _degrees(LON_RANGE),
    "lat": _degrees(LAT_RANGE),
}


def _rows[Row: NamedTuple](path: Path, row_type: type[Row]) -> list[Row]:
    name = path.name
    columns: tuple[str, ...] = row_type._fields
    converters = [_CONVERTERS[column] for column in columns]
    reader = csv.reader(io.StringIO(_decode(name, read_bytes(path)), newline=""))
    make: Callable[..., Row] = row_type
    rows: list[Row] = []
    try:
        if tuple(next(reader, ())) != columns:
            _fail(name, f"열 이름이 {', '.join(columns)}이(가) 아닙니다")
        for number, cells in enumerate(reader, start=2):
            if len(cells) != len(columns):
                _fail(name, f"{number}번째 줄의 열이 {len(columns)}개가 아닙니다")
            try:
                rows.append(
                    make(*[convert(cell) for convert, cell in zip(converters, cells, strict=True)])
                )
            except ValueError as exc:
                _fail(name, f"{number}번째 줄의 값이 올바르지 않습니다({exc})")
    except csv.Error as exc:
        _fail(name, f"CSV가 아닙니다({exc})")
    return rows


def _decode(name: str, data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        _fail(name, "UTF-8이 아닙니다")


def read_addresses(folder: Path) -> list[AddressRow]:
    return _rows(folder / ADDRESSES_NAME, AddressRow)


def read_lots(folder: Path) -> list[LotRow]:
    return _rows(folder / LOTS_NAME, LotRow)


def read_buildings(folder: Path) -> list[BuildingRow]:
    return _rows(folder / BUILDINGS_NAME, BuildingRow)


def read_houses(folder: Path) -> list[HouseRow]:
    return _rows(folder / HOUSES_NAME, HouseRow)


def csv_gz(columns: Sequence[str], rows: Iterable[Sequence[object]]) -> bytes:
    text = io.StringIO(newline="")
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return gzip_bytes(text.getvalue().encode("utf-8"))


def gzip_bytes(data: bytes) -> bytes:
    return gzip.compress(data, 9, mtime=0)


# --- 이름과 도로 -------------------------------------------------------------------------------


def _document(path: Path) -> dict[str, Any]:
    try:
        document = json.loads(read_bytes(path))
    except (ValueError, RecursionError):
        _fail(path.name, "JSON이 아닙니다")
    if not isinstance(document, dict):
        _fail(path.name, "JSON 객체가 아닙니다")
    return document


def _named_codes(name: str, value: object, pattern: re.Pattern[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(pattern.fullmatch(code) for code in value):
        _fail(name, "코드와 이름의 목록이 아닙니다")
    return value


def read_names(folder: Path) -> Names:
    path = folder / NAMES_NAME
    document = _document(path)
    roads = _named_codes(path.name, document.get("roads"), _ROAD_CODE)
    towns = _named_codes(path.name, document.get("towns"), _TOWN_CODE)
    if not all(isinstance(road, str) and road for road in roads.values()):
        _fail(path.name, "도로명이 글자가 아닙니다")
    if len(set(roads.values())) != len(roads):
        _fail(path.name, "같은 도로명이 두 코드에 있습니다")
    pairs: dict[str, tuple[str, str]] = {}
    for code, pair in towns.items():
        if not (
            isinstance(pair, list) and len(pair) == 2 and all(isinstance(p, str) for p in pair)
        ):
            _fail(path.name, "읍·면·동과 리의 쌍이 아닙니다")
        pairs[code] = (pair[0], pair[1])
    return Names(dict(roads), pairs)


def names_json(names: Names) -> bytes:
    document = {
        "roads": dict(sorted(names.roads.items())),
        "towns": {code: list(pair) for code, pair in sorted(names.towns.items())},
    }
    text = json.dumps(document, ensure_ascii=False, indent=0, separators=(",", ":"))
    return (text + "\n").encode("utf-8")


def _road_line(name: str, feature: object) -> RoadLine:
    try:
        properties, geometry = _mapping(feature)["properties"], _mapping(feature)["geometry"]
        osm_id, road = _mapping(properties)["osm_id"], _mapping(properties)["name"]
        kind = _mapping(geometry)["type"]
        coords = [(float(x), float(y)) for x, y in _mapping(geometry)["coordinates"]]
    except (KeyError, TypeError, ValueError):
        _fail(name, "선의 형식이 올바르지 않습니다")
    if not (isinstance(osm_id, int) and isinstance(road, str) and road and kind == "LineString"):
        _fail(name, "선의 속성이 올바르지 않습니다")
    inside = all(
        LON_RANGE[0] <= x <= LON_RANGE[1] and LAT_RANGE[0] <= y <= LAT_RANGE[1] for x, y in coords
    )
    if not coords or not inside:
        _fail(name, f"선 {osm_id}의 좌표가 올바르지 않습니다")
    return RoadLine(osm_id, road, coords)


def _mapping(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("객체가 아닙니다")
    return value


def read_road_lines(folder: Path) -> list[RoadLine]:
    path = folder / ROADS_NAME
    features = _document(path).get("features")
    if not isinstance(features, list):
        _fail(path.name, "GeoJSON FeatureCollection이 아닙니다")
    return [_road_line(path.name, feature) for feature in features]


def roads_geojson_gz(lines: Iterable[RoadLine]) -> bytes:
    body = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"osm_id": line.osm_id, "name": line.name},
                "geometry": {"type": "LineString", "coordinates": [list(c) for c in line.coords]},
            }
            for line in lines
        ],
    }
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return gzip_bytes(text.encode("utf-8"))


# --- 받은 시각 ---------------------------------------------------------------------------------


def retrieved_line(moment: datetime) -> str:
    return f"{RETRIEVED_PREFIX}{moment:{_RETRIEVED_FORMAT}}"


def read_retrieved_at(folder: Path) -> datetime:
    """README에 적은 원본을 받은 시각(UTC)."""
    path = folder / README_NAME
    for line in _decode(path.name, read_bytes(path)).splitlines():
        if not line.startswith(RETRIEVED_PREFIX):
            continue
        try:
            moment = datetime.strptime(line[len(RETRIEVED_PREFIX) :], _RETRIEVED_FORMAT)
        except ValueError:
            break
        return moment.replace(tzinfo=UTC)
    _fail(path.name, "원본을 받은 시각을 읽을 수 없습니다")

"""스냅샷 파일의 읽기와 검사. 저장소의 파일도 밖에서 온 것처럼 다룬다."""

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from chigis.address import snapshot_files as files
from chigis.address.checks import building_checks, juso_checks, road_checks
from chigis.address.records import AddressRow, BuildingRow, HouseRow, LotRow, Names, RoadLine
from chigis.catalog.quality import QualityCheck
from tests.address import support


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    support.write_snapshots(tmp_path)
    return tmp_path / "snapshots"


def test_the_written_files_read_back_the_same(folder: Path) -> None:
    juso, sbiz, roads = (folder / name for name in (files.JUSO_ID, files.SBIZ_ID, files.ROADS_ID))

    assert files.read_addresses(juso) == support.ADDRESSES
    assert files.read_lots(juso) == support.LOTS
    assert files.read_names(juso) == support.NAMES
    assert files.read_buildings(sbiz) == support.BUILDINGS
    assert files.read_road_lines(roads) == support.LINES
    assert files.read_houses(roads) == support.HOUSES
    assert files.read_retrieved_at(juso) == support.RETRIEVED_AT


def test_the_same_content_is_always_the_same_bytes() -> None:
    columns, rows = ("a", "b"), [("1", "가")]

    assert files.csv_gz(columns, rows) == files.csv_gz(columns, rows)
    assert gzip.decompress(files.csv_gz(columns, rows)).decode("utf-8") == "a,b\n1,가\n"


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"plain text", "읽을 수 없습니다"),
        (gzip.compress(b"\xff\xfe"), "UTF-8"),
        (gzip.compress(b"road_code,underground,main,sub\n"), "열 이름"),
        (gzip.compress(b""), "열 이름"),
    ],
)
def test_a_broken_table_is_refused(folder: Path, content: bytes, reason: str) -> None:
    (folder / files.JUSO_ID / files.ADDRESSES_NAME).write_bytes(content)

    with pytest.raises(files.AddressFileError, match=reason) as caught:
        files.read_addresses(folder / files.JUSO_ID)

    assert str(caught.value).startswith("addresses.csv.gz")


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("471300000001,0,2,0,129.2", "열이 7개가 아닙니다"),
        ("471300000001,0,2,0,129.2,35.8,1,x", "열이 7개가 아닙니다"),
        ("47130000001,0,2,0,129.2,35.8,1", "코드의 형식"),
        ("471300000001,3,2,0,129.2,35.8,1", "0, 1, 2"),
        ("471300000001,0,-2,0,129.2,35.8,1", "0 이상의 정수"),
        ("471300000001,0,2,0,35.8,129.2,1", "경주 주변의 좌표"),
        ("471300000001,0,2,0,nan,35.8,1", "경주 주변의 좌표"),
    ],
)
def test_a_wrong_value_names_the_line(folder: Path, line: str, reason: str) -> None:
    text = f"road_code,underground,main,sub,lon,lat,shops\n{line}\n"
    path = folder / files.SBIZ_ID / files.BUILDINGS_NAME
    path.write_bytes(gzip.compress(text.encode()))

    with pytest.raises(files.AddressFileError, match=reason) as caught:
        files.read_buildings(folder / files.SBIZ_ID)

    assert "2번째 줄" in str(caught.value)


def test_a_file_that_unpacks_too_large_is_not_read(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "MAX_BYTES", 100)

    with pytest.raises(files.AddressFileError, match="크기"):
        files.read_addresses(folder / files.JUSO_ID)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        (files.NAMES_NAME, b"{"),
        (files.NAMES_NAME, b"[]"),
        (files.NAMES_NAME, b'{"roads": {"1": "x"}, "towns": {}}'),
        (files.NAMES_NAME, b'{"roads": {"471300000001": ""}, "towns": {}}'),
        (
            files.NAMES_NAME,
            b'{"roads": {"471300000001": "a", "471300000002": "a"}, "towns": {}}',
        ),
        (files.NAMES_NAME, b'{"roads": {}, "towns": {"4713010100": ["x"]}}'),
    ],
)
def test_broken_names_are_refused(folder: Path, name: str, content: bytes) -> None:
    (folder / files.JUSO_ID / name).write_bytes(content)

    with pytest.raises(files.AddressFileError):
        files.read_names(folder / files.JUSO_ID)


def road_json(geometry: object, properties: object) -> bytes:
    feature = {"type": "Feature", "geometry": geometry, "properties": properties}
    body = {"type": "FeatureCollection", "features": [feature]}
    return gzip.compress(json.dumps(body).encode())


LINE = {"type": "LineString", "coordinates": [[129.2, 35.8], [129.3, 35.8]]}
PROPERTIES = {"osm_id": 1, "name": "시험로"}


@pytest.mark.parametrize(
    "content",
    [
        gzip.compress(b'{"type": "x"}'),
        road_json(None, PROPERTIES),
        road_json(LINE, {"osm_id": "1", "name": "시험로"}),
        road_json(LINE, {"osm_id": 1, "name": ""}),
        road_json({"type": "LineString", "coordinates": [[1, 2]]}, PROPERTIES),
        road_json({"type": "LineString", "coordinates": []}, PROPERTIES),
        road_json({"type": "LineString", "coordinates": [[129.2]]}, PROPERTIES),
    ],
)
def test_broken_roads_are_refused(folder: Path, content: bytes) -> None:
    (folder / files.ROADS_ID / files.ROADS_NAME).write_bytes(content)

    with pytest.raises(files.AddressFileError):
        files.read_road_lines(folder / files.ROADS_ID)


@pytest.mark.parametrize("text", ["# 시험\n", "- 원본을 받은 시각(UTC): 어제\n"])
def test_the_retrieval_time_must_be_readable(folder: Path, text: str) -> None:
    (folder / files.JUSO_ID / "README.md").write_text(text, encoding="utf-8")

    with pytest.raises(files.AddressFileError, match="받은 시각"):
        files.read_retrieved_at(folder / files.JUSO_ID)

    assert files.retrieved_line(datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)).endswith(
        "2026-01-02T03:04:05Z"
    )


def failed(checks: list[QualityCheck], status: str = "fail") -> set[str]:
    return {check.check_id for check in checks if check.status == status}


def test_juso_checks_find_what_cannot_be_placed() -> None:
    good = juso_checks(support.ADDRESSES, support.LOTS, support.NAMES, None)
    first = support.ADDRESSES[0]
    broken = juso_checks(
        [first, first._replace(postal_code="1234"), first._replace(main=999, road_code="4" * 12)],
        [LotRow(support.A, 0, 999, 0, "4713099999", 0, 1, 0)],
        support.NAMES,
        {"addresses": 100, "lots": 2},
    )

    assert failed(good) == set()
    assert failed(good, "warn") == set()
    assert failed(broken) == {"unique_keys", "road_codes_named", "town_codes_named", "lots_refer"}
    assert failed(broken, "warn") == {"postal_codes", "count_change"}


def test_building_checks_need_the_address_list_and_the_city() -> None:
    keys = {row.key for row in support.ADDRESSES}
    outside = BuildingRow(support.A, 0, 999, 0, 128.0, 34.0, 1)
    city = support.city_box()

    good = building_checks(support.BUILDINGS, keys, city, None)
    broken = building_checks([outside], keys, city, None)
    skipped = building_checks(support.BUILDINGS, None, None, None)

    assert failed(good) | failed(good, "warn") == set()
    assert failed(broken) == {"buildings_refer"}
    assert failed(broken, "warn") == {"buildings_inside"}
    assert failed(skipped, "warn") == {"buildings_refer", "buildings_inside"}


def test_road_checks_refuse_unknown_road_names() -> None:
    roads = set(support.NAMES.roads.values())
    city = support.city_box()
    unknown = RoadLine(9, "없는길", [(129.2, 35.8), (129.3, 35.8)])
    outside = HouseRow(support.A, 1, 0, 128.0, 34.0)

    good = road_checks(support.LINES, support.HOUSES, roads, city, None)
    broken = road_checks([unknown], [outside], roads, city, None)
    skipped = road_checks(support.LINES, support.HOUSES, None, None, None)

    assert failed(good) | failed(good, "warn") == set()
    assert failed(broken) == {"roads_named"}
    assert failed(broken, "warn") == {"houses_inside"}
    assert failed(skipped, "warn") == {"roads_named", "houses_inside"}


def test_names_are_written_sorted() -> None:
    names = Names({"471300000002": "b", "471300000001": "a"}, {"4713010100": ("가", "")})

    document = json.loads(files.names_json(names))

    assert list(document["roads"]) == ["471300000001", "471300000002"]
    assert files.csv_gz(AddressRow._fields, []) != b""

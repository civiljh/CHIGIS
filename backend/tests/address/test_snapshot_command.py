"""원본에서 스냅샷 만들기. 원본은 실제 파일의 모양만 흉내 낸 지어낸 자료다."""

import csv
import io
import json
from pathlib import Path

import pytest

from chigis.address import snapshot_files as files
from chigis.address.records import AddressRow, BuildingRow, HouseRow, LotRow
from chigis.address.snapshot import SnapshotBuildError, build_snapshot, main
from chigis.ingest.osm_model import OsmData
from chigis.ingest.osm_overpass import parse_boundary, parse_waterways
from chigis.ingest.osm_snapshot import snapshot_folder, write_snapshot
from tests.address import support
from tests.data_support import FIXED_NOW, zip_bytes
from tests.ingest import osm_support

CITY_ROAD = "471300000001"
TOWN = "4713010100"


def juso_row(
    road: str = CITY_ROAD,
    main: str = "1",
    sub: str = "0",
    ident: str = "A1",
    building: tuple[str, str] = ("", ""),
    name: str = "시험로",
) -> str:
    cells = [ident, TOWN, "경상북도", "경주시", "가상동", "", "0", "12", "3", road, name, "0", main,
             sub, "", "", "38000", "", "", "", "", building[0], building[1], ""]  # fmt: skip
    return "|".join(cells)


def jibun_row(ident: str = "A1", lot: str = "900") -> str:
    cells = [ident, TOWN, "경상북도", "경주시", "가상동", "", "0", lot, "1", "", "", "", "", ""]
    return "|".join(cells)


def juso_zip(tmp_path: Path, addresses: list[str], lots: list[str]) -> Path:
    path = tmp_path / "RNADDR_KOR_2611.zip"
    encoded = {
        "rnaddrkor_gyeongbuk.txt": "".join(f"{row}\r\n" for row in addresses).encode("cp949"),
        "jibun_rnaddrkor_gyeongbuk.txt": "".join(f"{row}\r\n" for row in lots).encode("cp949"),
        "설명서.txt": "시험".encode("cp949"),
        "rnaddrkor_seoul.txt": b"x",
    }
    path.write_bytes(zip_bytes(encoded))
    return path


def shops_zip(tmp_path: Path, rows: list[tuple[str, str, str, float, float]]) -> Path:
    header = ["상호명", "도로명코드", "건물본번지", "건물부번지", "경도", "위도"]
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(header)
    writer.writerows([("시험상회", *row) for row in rows])
    path = tmp_path / "shops_20260930.zip"
    member = "소상공인시장진흥공단_상가(상권)정보_경북_202609.csv"
    content = text.getvalue().encode("utf-8-sig")
    path.write_bytes(zip_bytes({member: content}, cp949_names=False))
    return path


def way(ident: int, points: list[tuple[float, float]], **tags: str) -> dict[str, object]:
    geometry = [{"lon": lon, "lat": lat} for lon, lat in points]
    return {"type": "way", "id": ident, "tags": tags, "geometry": geometry}


def roads_json(tmp_path: Path, elements: list[dict[str, object]]) -> Path:
    path = tmp_path / "roads.json"
    body = {"osm3s": {"timestamp_osm_base": "2026-12-24T00:00:00Z"}, "elements": elements}
    path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    return path


def house(
    number: str, lon: float = 129.201, lat: float = 35.84, city: str | None = None
) -> dict[str, object]:
    tags = {"addr:street": "시험로", "addr:housenumber": number}
    if city is not None:
        tags["addr:city"] = city
    return {"type": "node", "id": 100, "lon": lon, "lat": lat, "tags": tags}


OUTLINE = way(
    5,
    [(129.203, 35.84), (129.2032, 35.84), (129.2032, 35.8402), (129.203, 35.84)],
    **{"addr:street": "시험로", "addr:housenumber": "4"},
)
RELATION = {
    "type": "relation",
    "id": 6,
    "tags": {"addr:street": "시험로", "addr:housenumber": "5"},
    "bounds": {"minlon": 129.204, "maxlon": 129.206, "minlat": 35.84, "maxlat": 35.842},
}
ELEMENTS = [
    way(2, [(129.2, 35.84), (129.21, 35.84)], highway="residential", name="시험로"),
    way(1, [(129.21, 35.84), (129.22, 35.84)], highway="residential", name="시험로"),
    way(3, [(127.0, 37.0), (127.1, 37.0)], highway="residential", name="시험로"),  # 다른 도시
    way(4, [(129.2, 35.85), (129.21, 35.85)], highway="residential", name="모르는길"),
    house("1"),
    house("2-3", 129.202),
    house("1", 127.0, 37.0),  # 경계 밖
    house("12동"),  # 번호가 아니다
    house("3", city="포항시"),
    OUTLINE,
    RELATION,
]


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    support.write_catalog(data)
    write_snapshot(
        snapshot_folder(data),
        OsmData(
            parse_boundary(osm_support.boundary_response(), osm_support.BOUNDARY_QUERY, FIXED_NOW),
            parse_waterways(
                osm_support.waterways_response(), osm_support.WATERWAYS_QUERY, FIXED_NOW
            ),
        ),
    )
    return data


@pytest.fixture
def raw(tmp_path: Path) -> tuple[Path, Path, Path]:
    folder = tmp_path / "raw"
    folder.mkdir()
    addresses = [
        juso_row(building=("시군구 이름", "대장 이름")),
        juso_row(main="2", ident="A2", building=("시군구만", "")),
        juso_row(road="111100000001", ident="A3"),  # 다른 시
    ]
    shops = [
        (CITY_ROAD, "1", "", 129.2001, 35.8401),
        (CITY_ROAD, "1", "0", 129.2003, 35.8403),
        (CITY_ROAD, "1", "0", 129.2005, 35.8405),
        (CITY_ROAD, "2", "0", 127.0, 37.0),  # 경계 밖
        (CITY_ROAD, "77", "0", 129.2, 35.84),  # 주소 목록에 없다
        ("111100000001", "1", "0", 127.0, 37.0),
    ]
    return (
        juso_zip(folder, addresses, [jibun_row(), jibun_row("A3"), jibun_row()]),
        shops_zip(folder, shops),
        roads_json(folder, ELEMENTS),
    )


def build(data_dir: Path, raw: tuple[Path, Path, Path]) -> object:
    return build_snapshot(*raw, data_dir=data_dir, out=data_dir / "snapshots")


def test_the_snapshot_holds_only_gyeongju(data_dir: Path, raw: tuple[Path, Path, Path]) -> None:
    report = build_snapshot(*raw, data_dir=data_dir, out=data_dir / "snapshots")

    folder = data_dir / "snapshots"
    juso = folder / files.JUSO_ID
    assert files.read_addresses(juso) == [
        AddressRow(CITY_ROAD, 0, 1, 0, TOWN, 0, 12, 3, "38000", "대장 이름"),
        AddressRow(CITY_ROAD, 0, 2, 0, TOWN, 0, 12, 3, "38000", "시군구만"),
    ]
    assert files.read_lots(juso) == [LotRow(CITY_ROAD, 0, 1, 0, TOWN, 0, 900, 1)]
    assert files.read_names(juso).towns == {TOWN: ("가상동", "")}
    assert files.read_buildings(folder / files.SBIZ_ID) == [
        BuildingRow(CITY_ROAD, 0, 1, 0, 129.2003, 35.8403, 3)
    ]
    roads = folder / files.ROADS_ID
    assert [line.osm_id for line in files.read_road_lines(roads)] == [1, 2]
    houses = files.read_houses(roads)
    assert [(h.main, h.sub) for h in houses] == [(1, 0), (2, 3), (4, 0), (5, 0)]
    assert houses[3] == HouseRow(CITY_ROAD, 5, 0, 129.205, 35.841)
    assert report.dropped == {"상가": 1, "도로": 1, "번지": 1}
    assert report.counts["주소"] == 2
    assert [name for name, _, _ in report.files] == [
        "juso_addresses/addresses.csv.gz",
        "juso_addresses/lots.csv.gz",
        "juso_addresses/names.json",
        "sbiz_building_points/buildings.csv.gz",
        "osm_roads/roads.geojson.gz",
        "osm_roads/houses.csv.gz",
    ]


def test_the_readme_says_where_it_came_from(data_dir: Path, raw: tuple[Path, Path, Path]) -> None:
    build(data_dir, raw)

    readme = (data_dir / "snapshots" / files.JUSO_ID / "README.md").read_text(encoding="utf-8")
    assert "행정안전부" in readme
    assert "자료 기준일: 2026년 11월 자료" in readme
    assert "원본 파일: `RNADDR_KOR_2611.zip`" in readme
    assert "sha256" in readme
    assert "`road_code` 도로명코드" in readme
    shops = (data_dir / "snapshots" / files.SBIZ_ID / "README.md").read_text(encoding="utf-8")
    assert "자료 기준일: 2026년 9월 자료" in shops
    assert files.read_retrieved_at(data_dir / "snapshots" / files.ROADS_ID)


def test_the_same_originals_give_the_same_bytes_and_can_be_fetched(
    data_dir: Path, raw: tuple[Path, Path, Path]
) -> None:
    build(data_dir, raw)
    folder = data_dir / "snapshots"
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}

    build(data_dir, raw)

    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before
    support.write_boundary(data_dir)
    outcomes = support.fetch_sources(data_dir)
    assert [o.record_count for o in outcomes] == [2, 1, 6]
    assert [o.quality_summary["fail"] for o in outcomes] == [0, 0, 0]


def wrong_columns(folder: Path) -> tuple[int, Path]:
    return 0, juso_zip(folder, ["a|b"], [])


def no_city_address(folder: Path) -> tuple[int, Path]:
    return 0, juso_zip(folder, [juso_row(road="111100000001")], [])


def duplicated_address(folder: Path) -> tuple[int, Path]:
    return 0, juso_zip(folder, [juso_row(), juso_row(ident="A2")], [])


def shared_road_name(folder: Path) -> tuple[int, Path]:
    other = juso_row(road="471300000002", ident="A2")
    return 0, juso_zip(folder, [juso_row(), other], [])


def bad_number(folder: Path) -> tuple[int, Path]:
    return 0, juso_zip(folder, [juso_row(main="1a")], [])


def not_a_zip(folder: Path) -> tuple[int, Path]:
    path = folder / "x.zip"
    path.write_bytes(b"not a zip")
    return 0, path


def shop_without_column(folder: Path) -> tuple[int, Path]:
    path = folder / "shops.zip"
    path.write_bytes(zip_bytes({"상가_경북.csv": b"a,b\n1,2\n"}, cp949_names=False))
    return 1, path


def shop_bad_coordinate(folder: Path) -> tuple[int, Path]:
    return 1, shops_zip(folder, [(CITY_ROAD, "1", "0", "x", 35.8)])  # type: ignore[list-item]


def roads_not_json(folder: Path) -> tuple[int, Path]:
    path = folder / "bad.json"
    path.write_bytes(b"<html>502</html>")
    return 2, path


def roads_without_streets(folder: Path) -> tuple[int, Path]:
    return 2, roads_json(folder, [house("1")])


def roads_broken_element(folder: Path) -> tuple[int, Path]:
    return 2, roads_json(folder, [{"type": "way", "tags": {"highway": "x", "name": "시험로"}}])


@pytest.mark.parametrize(
    "breaking",
    [
        wrong_columns,
        no_city_address,
        duplicated_address,
        shared_road_name,
        bad_number,
        not_a_zip,
        shop_without_column,
        shop_bad_coordinate,
        roads_not_json,
        roads_without_streets,
        roads_broken_element,
    ],
)
def test_a_bad_original_keeps_the_existing_snapshot(
    data_dir: Path, raw: tuple[Path, Path, Path], tmp_path: Path, breaking: object
) -> None:
    build(data_dir, raw)
    folder = data_dir / "snapshots"
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    bad = tmp_path / "bad"
    bad.mkdir()
    position, path = breaking(bad)  # type: ignore[operator]
    changed = list(raw)
    changed[position] = path

    with pytest.raises(SnapshotBuildError):
        build(data_dir, (changed[0], changed[1], changed[2]))

    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before


def test_the_command_prints_the_counts_and_the_failure(
    data_dir: Path,
    raw: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(data_dir))
    out = tmp_path / "out"
    juso, shops, roads = (str(p) for p in raw)

    assert main([juso, shops, roads, "--out", str(out)]) == 0

    printed = capsys.readouterr().out
    assert "주소 2," in printed
    assert "뺀 것: 상가 1, 도로 1, 번지 1" in printed
    assert (out / files.ROADS_ID / "roads.geojson.gz").is_file()
    assert main([juso, shops, str(tmp_path / "없음.json")]) == 1
    errors = capsys.readouterr().err
    assert "오류:" in errors
    assert "그대로 둡니다" in errors
    assert not (data_dir / "snapshots" / files.JUSO_ID).exists()


@pytest.mark.parametrize(("failing", "kept"), [(1, True), (2, False)])
def test_a_failed_swap_is_reported_as_it_is(
    data_dir: Path,
    raw: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failing: int,
    kept: bool,
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(data_dir))
    real = Path.replace
    calls = 0

    def fail_at(self: Path, target: Path) -> Path:
        nonlocal calls
        calls += 1
        if calls == failing:
            raise OSError(5, "시험용 오류")
        return real(self, target)

    monkeypatch.setattr(Path, "replace", fail_at)
    out = tmp_path / "out"

    assert main([*(str(p) for p in raw), "--out", str(out)]) == 1

    errors = capsys.readouterr().err
    assert "시험용 오류" in errors
    assert ("그대로 둡니다" in errors) is kept
    assert ("일부 파일만 새것일 수" in errors) is not kept
    assert not list(out.rglob("*.part"))


def test_the_command_help_is_korean(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--help"])

    assert stopped.value.code == 0
    assert "--out" in capsys.readouterr().out

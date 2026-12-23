import hashlib
import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

import geopandas as gpd
import httpx
import pytest
from shapely.geometry import Polygon

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, read_manifest
from chigis.catalog.quality import QualityCheck
from chigis.ingest.context import DatasetOutcome
from chigis.ingest.errors import InvalidDownloadError, QualityFailedError, SourceRefusedError
from chigis.ingest.khs_boundary import fetch_boundary, request_url
from tests.data_support import (
    FIXED_NOW,
    HTML_BLOCK_PAGE,
    LAYER_NAMES,
    Rig,
    Site,
    build_boundary_zip,
    build_empty_region_zip,
    build_world,
    default_sites,
    fake_code,
    make_rig,
    zip_bytes,
)

BOUNDARY_ID = "khs_designated_boundary"
# 사이트 스크립트와 같은 이중 인코딩. 구현에서 가져오지 않고 그대로 적어 고정한다.
EXPECTED_URL = (
    "https://gis-heritage.go.kr/board/heritageDownload/downloadFilesAll2.do"
    "?searchKeyword=&sidoList=&sggList=ADD1471300&jjgbList=&jjgbList2=&tab=1"
    "&searchParams=%25EC%2586%258C%25EC%259E%25AC%25EC%25A7%2580%253A%25EA%25B2%25BD"
    "%25EC%2583%2581%25EB%25B6%2581%25EB%258F%2584%253E%25EA%25B2%25BD%25EC%25A3%25BC"
    "%25EC%258B%259C%2520%2520%252F%2520"
)
COLUMNS = [
    "heritage_code",
    "designation_code",
    "designation_name",
    "name",
    "area_attr_m2",
    "zone_kind",
    "source_layer",
    "geometry",
]
CHECK_IDS = [
    "not_empty",
    "required_fields",
    "unique_code",
    "code_format",
    "crs",
    "geometry_valid",
    "bounds",
    "area_consistency",
    "count_change",
]


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = make_rig(tmp_path, build_world())
    yield made
    made.close()


def folder_of(rig: Rig) -> Path:
    return rig.data_dir / "raw" / BOUNDARY_ID


def files_in(folder: Path) -> list[str]:
    if not folder.exists():
        return []
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


def check(manifest: Manifest, check_id: str) -> QualityCheck:
    return next(entry for entry in manifest.quality if entry.check_id == check_id)


def fetch_with(rig: Rig, zip_data: bytes, *, force: bool = False) -> DatasetOutcome:
    rig.server.boundary_zip = zip_data
    return fetch_boundary(rig.new_run(force=force))


def test_request_url_is_the_pinned_literal() -> None:
    assert request_url() == EXPECTED_URL


def test_the_request_sent_has_the_pinned_query(rig: Rig) -> None:
    fetch_boundary(rig.new_run())

    sent = rig.server.seen[0]
    assert (sent.host, sent.path) == (
        "gis-heritage.go.kr",
        "/board/heritageDownload/downloadFilesAll2.do",
    )
    assert sent.raw_query == EXPECTED_URL.split("?", 1)[1]
    assert sent.user_agent == "geo-data-fetcher/0.1"


def test_fixture_zip_matches_the_real_one_in_shape() -> None:
    data = build_boundary_zip()

    with zipfile.ZipFile(io.BytesIO(data), metadata_encoding="cp437") as archive:
        infos = archive.infolist()
    with zipfile.ZipFile(io.BytesIO(data), metadata_encoding="cp949") as archive:
        names = archive.namelist()

    assert all(info.flag_bits & 0x800 == 0 for info in infos)
    assert len(infos) == 24
    assert not any(name.endswith(".cpg") for name in names)
    assert {name.rsplit(".", 1)[0] for name in names} == set(LAYER_NAMES)
    assert "국가지정유산.shp" in names
    assert "국가지정유산.shp" not in [info.filename for info in infos]


def test_fetch_stores_geopackage_source_and_manifest(rig: Rig) -> None:
    outcome = fetch_boundary(rig.new_run())

    folder = folder_of(rig)
    assert (outcome.state, outcome.record_count, outcome.quality_summary) == (
        "fetched",
        5,
        {"pass": 9, "warn": 0, "fail": 0},
    )
    assert files_in(folder) == ["boundary.gpkg", "downloads.jsonl", MANIFEST_FILENAME, "source.zip"]
    frame = gpd.read_file(folder / "boundary.gpkg", layer="boundary")
    assert frame.crs is not None
    assert frame.crs.to_epsg() == 5179
    assert list(frame.columns) == COLUMNS
    assert set(frame.geom_type) == {"MultiPolygon"}
    assert frame["zone_kind"].value_counts().to_dict() == {"designated": 3, "protection": 2}
    assert set(frame["name"]) == {s.name for s in default_sites()}
    assert frame["heritage_code"].str.fullmatch(r"[0-9]{17}").all()
    assert frame["area_attr_m2"].tolist() == [
        s.attribute_area() for s in rig_sites_in_output_order(frame)
    ]
    two_part = frame[frame["source_layer"] == "시도지정유산"].geometry.iloc[0]
    assert len(two_part.geoms) == 2


def rig_sites_in_output_order(frame: gpd.GeoDataFrame) -> list[Site]:
    by_key = {(s.layer, s.code): s for s in default_sites()}
    return [by_key[(row.source_layer, row.heritage_code)] for row in frame.itertuples()]


def test_manifest_records_provenance_and_quality(rig: Rig) -> None:
    fetch_boundary(rig.new_run())

    manifest = read_manifest(folder_of(rig) / MANIFEST_FILENAME)
    assert manifest is not None
    assert (manifest.dataset_id, manifest.record_count, manifest.retrieved_at) == (
        BOUNDARY_ID,
        5,
        FIXED_NOW,
    )
    assert manifest.counts == {"designated": 3, "protection": 2}
    assert manifest.inputs == {}
    source, output = manifest.files
    assert (source.path, source.role, source.origin, source.url) == (
        "source.zip",
        "source",
        "downloaded",
        EXPECTED_URL,
    )
    assert source.sha256 == hashlib.sha256(rig.server.boundary_zip or b"").hexdigest()
    assert (output.path, output.role, output.origin, output.url) == (
        "boundary.gpkg",
        "derived",
        None,
        None,
    )
    assert [entry.check_id for entry in manifest.quality] == CHECK_IDS
    assert {entry.status for entry in manifest.quality} == {"pass"}
    assert manifest.details["unique_heritage_codes"] == 3
    assert manifest.details["region_code"] == "ADD1471300"
    assert manifest.details["layer_counts"] == {
        "국가지정유산": 2,
        "시도지정유산": 1,
        "국가등록문화유산": 0,
        "시도등록문화유산": 0,
        "국가지정유산보호구역": 2,
        "시도지정유산보호구역": 0,
    }
    assert manifest.tool_version == "0.0-test"
    assert any("레코드가 0건인 정상 ZIP" in note for note in manifest.notes)


def test_second_run_makes_no_request_and_changes_nothing(rig: Rig) -> None:
    fetch_boundary(rig.new_run())
    folder = folder_of(rig)
    before = {name: (folder / name).read_bytes() for name in files_in(folder)}
    requests_before = len(rig.server.seen)

    outcome = fetch_boundary(rig.new_run())

    assert outcome.state == "skipped"
    assert len(rig.server.seen) == requests_before
    assert {name: (folder / name).read_bytes() for name in files_in(folder)} == before


def test_force_requests_the_zip_again(rig: Rig) -> None:
    fetch_boundary(rig.new_run())

    outcome = fetch_boundary(rig.new_run(force=True))

    assert outcome.state == "fetched"
    assert len(rig.server.seen) == 2
    log_lines = (folder_of(rig) / "downloads.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(log_lines) == 2


def test_missing_manifest_rebuilds_from_the_stored_zip_without_requests(rig: Rig) -> None:
    fetch_boundary(rig.new_run())
    (folder_of(rig) / MANIFEST_FILENAME).unlink()

    outcome = fetch_boundary(rig.new_run())

    assert outcome.state == "rebuilt"
    assert len(rig.server.seen) == 1
    manifest = read_manifest(folder_of(rig) / MANIFEST_FILENAME)
    assert manifest is not None
    assert manifest.files[0].origin == "downloaded"


def test_damaged_output_is_rebuilt_from_the_stored_zip(rig: Rig) -> None:
    fetch_boundary(rig.new_run())
    output = folder_of(rig) / "boundary.gpkg"
    output.write_bytes(output.read_bytes() + b"damaged")

    outcome = fetch_boundary(rig.new_run())

    assert outcome.state == "rebuilt"
    assert len(rig.server.seen) == 1
    assert read_manifest(folder_of(rig) / MANIFEST_FILENAME) is not None
    assert len(gpd.read_file(output, layer="boundary")) == 5


def test_zero_record_zip_fails_and_publishes_nothing(rig: Rig) -> None:
    with pytest.raises(QualityFailedError) as caught:
        fetch_with(rig, build_empty_region_zip())

    failed = {c.check_id: c for c in caught.value.checks if c.status == "fail"}
    assert list(failed) == ["not_empty"]
    assert "0건" in failed["not_empty"].message
    assert files_in(folder_of(rig)) == []


def test_failed_refetch_keeps_the_previous_result(rig: Rig) -> None:
    fetch_boundary(rig.new_run())
    folder = folder_of(rig)
    before = {name: (folder / name).read_bytes() for name in files_in(folder)}

    with pytest.raises(QualityFailedError):
        fetch_with(rig, build_empty_region_zip(), force=True)

    assert {name: (folder / name).read_bytes() for name in files_in(folder)} == before


@pytest.mark.parametrize("crs", ["EPSG:5186", "EPSG:5174", "EPSG:4326"])
def test_a_layer_in_another_crs_fails(rig: Rig, crs: str) -> None:
    sites = [Site(fake_code("11", 1), "시험용 가", x=1_153_000.0)]

    with pytest.raises(QualityFailedError) as caught:
        fetch_with(rig, build_boundary_zip(sites, crs=crs))

    crs_check = next(c for c in caught.value.checks if c.check_id == "crs")
    assert crs_check.status == "fail"
    assert files_in(folder_of(rig)) == []


def test_missing_crs_is_not_guessed(rig: Rig) -> None:
    with pytest.raises(QualityFailedError) as caught:
        fetch_with(rig, build_boundary_zip(crs=None))

    by_id = {c.check_id: c for c in caught.value.checks}
    assert by_id["crs"].status == "fail"
    assert "추측하지 않" in by_id["crs"].message
    assert by_id["bounds"].status == "warn"
    assert "검사하지 못했습니다" in by_id["bounds"].message
    assert by_id["area_consistency"].status == "warn"
    assert files_in(folder_of(rig)) == []


def test_missing_layer_is_rejected(rig: Rig) -> None:
    with pytest.raises(InvalidDownloadError, match="레이어가 예상과 다릅니다"):
        fetch_with(rig, build_boundary_zip(layers=LAYER_NAMES[:5]))

    assert files_in(folder_of(rig)) == []


def test_unexpected_extra_layer_is_rejected(rig: Rig) -> None:
    extra = {"시험용추가.shp": b"", "시험용추가.shx": b"", "시험용추가.dbf": b""}

    with pytest.raises(InvalidDownloadError, match="시험용추가"):
        fetch_with(rig, build_boundary_zip(extra_members=extra))

    assert files_in(folder_of(rig)) == []


def test_encoding_hint_must_be_cp949_when_present(rig: Rig) -> None:
    with pytest.raises(InvalidDownloadError, match="인코딩"):
        fetch_with(rig, build_boundary_zip(cpg_text="UTF-8"))

    assert files_in(folder_of(rig)) == []
    assert fetch_with(rig, build_boundary_zip(cpg_text="CP949")).state == "fetched"


@pytest.mark.parametrize(
    "payload",
    [HTML_BLOCK_PAGE, b"", zip_bytes({"readme.txt": b"x"})],
    ids=["html", "empty", "no-layers"],
)
def test_content_that_is_not_the_expected_zip_is_rejected(rig: Rig, payload: bytes) -> None:
    with pytest.raises(InvalidDownloadError):
        fetch_with(rig, payload)

    assert files_in(folder_of(rig)) == []


def test_unsafe_zip_member_is_rejected(rig: Rig) -> None:
    data = build_boundary_zip(extra_members={"../evil.shp": b"x"})

    with pytest.raises(InvalidDownloadError, match="안전하지 않은"):
        fetch_with(rig, data)

    assert files_in(folder_of(rig)) == []
    assert not (rig.data_dir / "raw" / "evil.shp").exists()


def test_refusal_stops_without_retry_and_leaves_no_partial_file(rig: Rig) -> None:
    rig.server.refuse_from = 1
    context = rig.new_run()

    with pytest.raises(SourceRefusedError):
        fetch_boundary(context)

    assert len(rig.server.seen) == 1
    assert [p for p in folder_of(rig).rglob("*") if p.is_file()] == []


def test_warnings_are_reported_but_do_not_block_publishing(rig: Rig) -> None:
    bow_tie = Polygon(
        [
            (1_153_000, 1_760_000),
            (1_153_100, 1_760_100),
            (1_153_100, 1_760_000),
            (1_153_000, 1_760_100),
        ]
    )
    sites = [
        Site(fake_code("11", 1), "시험용 면적 불일치", x=1_153_000.0, area_attr=1),
        Site(fake_code("11", 2), "시험용 면적 0", x=1_153_300.0, area_attr=0),
        Site(fake_code("11", 3), "시험용 잘못된 기하", x=1_153_000.0, shape=bow_tie),
        Site(fake_code("11", 4), "시험용 중복", x=1_153_600.0),
        Site(fake_code("11", 4), "시험용 중복", x=1_153_900.0),
    ]

    outcome = fetch_with(rig, build_boundary_zip(sites))

    assert outcome.state == "fetched"
    manifest = read_manifest(folder_of(rig) / MANIFEST_FILENAME)
    assert manifest is not None
    assert [c.check_id for c in manifest.quality if c.status == "warn"] == [
        "unique_code",
        "geometry_valid",
        "area_consistency",
    ]
    area = check(manifest, "area_consistency")
    assert area.value == 3
    assert "속성 면적이 0인 항목이 1건" in area.message
    assert check(manifest, "unique_code").items == [f"designated:{fake_code('11', 4)} ×2"]
    assert any("area_consistency" in line for line in outcome.attention)
    assert len(gpd.read_file(folder_of(rig) / "boundary.gpkg", layer="boundary")) == 5


def test_shrinking_record_counts_are_flagged(rig: Rig) -> None:
    fetch_boundary(rig.new_run())
    fewer = [site for site in default_sites() if site.layer != "국가지정유산"]

    fetch_with(rig, build_boundary_zip(fewer), force=True)

    manifest = read_manifest(folder_of(rig) / MANIFEST_FILENAME)
    assert manifest is not None
    change = check(manifest, "count_change")
    assert change.status == "warn"
    assert change.items == ["designated: 3건 → 1건"]


def test_polygons_are_promoted_to_multipolygons_and_codes_stay_text(rig: Rig) -> None:
    sites = [Site(fake_code("11", 1), "시험용 단일 면", parts=1)]

    fetch_with(rig, build_boundary_zip(sites))

    manifest = read_manifest(folder_of(rig) / MANIFEST_FILENAME)
    assert manifest is not None
    assert manifest.details["source_geometry_types"] == {"Polygon": 1}
    frame = gpd.read_file(folder_of(rig) / "boundary.gpkg", layer="boundary")
    assert frame.geom_type.tolist() == ["MultiPolygon"]
    assert frame["heritage_code"].tolist() == [fake_code("11", 1)]


def test_transport_failure_text_never_reaches_stored_files(rig: Rig) -> None:
    rig.server.override = lambda request: httpx.Response(200, content=b"PK\x03\x04broken")

    with pytest.raises(InvalidDownloadError):
        fetch_boundary(rig.new_run())

    assert files_in(folder_of(rig)) == []

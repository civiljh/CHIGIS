"""`khs_alteration_criteria` 수집.

유산과 구역은 모두 지어낸 시험용이며 실제 서버에 접속하지 않는다.
"""

import json
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.catalog.quality import QualityCheck
from chigis.ingest.errors import (
    InvalidDownloadError,
    PrerequisiteError,
    QualityFailedError,
    SourceRefusedError,
)
from chigis.ingest.khs_attributes import ListItem, fetch_attributes
from chigis.ingest.khs_boundary import fetch_boundary
from chigis.ingest.khs_criteria import (
    CRITERIA_ID,
    build_groups,
    criteria_url,
    fetch_criteria,
    heritage_index,
    match_key,
    read_criteria_zip,
    zone_order,
)
from tests.data_support import Rig, build_world, fake_code, make_rig, zip_bytes
from tests.i18n.test_producers import assert_checks_translate

LAYER = "현상변경허용기준"
COLUMNS = ("유산코드", "국가유산명", "지정종목", "소재지", "구역명")
C1, C2, C3 = fake_code("11", 1), fake_code("12", 2), fake_code("21", 3)
FIRST, SECOND = "PMPG90000001", "PMPG90000002"


@dataclass(frozen=True)
class Row:
    group: str | None
    name: str | None
    zone: str | None
    shape: BaseGeometry
    designation: str | None = "시험용"
    address: str | None = "경상북도 경주시"


def area(index: int) -> Polygon:
    x = 1_153_000.0 + 200 * index
    return box(x, 1_760_000.0, x + 100, 1_760_100.0)


def listed(code: str) -> str:
    """가짜 목록 API가 그 코드에 쓰는 이름."""
    return f"시험용 유산 {code}"


def default_rows() -> list[Row]:
    """묶음 둘. 첫 묶음의 유산 둘은 같은 구역 셋을 되풀이한다. 둘째 묶음의 한 유산은 목록에 없다."""
    zones = [("1구역", area(0)), ("2-1구역", area(1)), ("2구역", area(2))]
    rows = [Row(FIRST, listed(code), zone, shape) for code in (C1, C2) for zone, shape in zones]
    rows += [
        Row(SECOND, listed(C3), "3구역", area(3)),
        Row(SECOND, "시험용 목록에 없는 유산", "3구역", area(3)),
    ]
    return rows


def criteria_zip(
    rows: Sequence[Row],
    *,
    crs: str = "EPSG:5179",
    layers: Sequence[str] = (LAYER,),
    drop_column: str | None = None,
) -> bytes:
    """허용기준 ZIP(셰이프파일 한 벌, CP949, `.cpg` 없음)을 만든다."""
    values = [(r.group, r.name, r.designation, r.address, r.zone) for r in rows]
    frame = pd.DataFrame(
        {
            column: pd.Series([row[index] for row in values], dtype="object")
            for index, column in enumerate(COLUMNS)
            if column != drop_column
        }
    )
    layer = gpd.GeoDataFrame(frame, geometry=[r.shape for r in rows], crs=crs)
    members: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory(prefix="chigis-test-criteria-") as scratch:
        folder = Path(scratch)
        for name in layers:
            layer.to_file(folder / f"{name}.shp", driver="ESRI Shapefile", encoding="cp949")
            for suffix in (".shp", ".shx", ".dbf", ".prj"):
                members[f"{name}{suffix}"] = (folder / f"{name}{suffix}").read_bytes()
    return zip_bytes(members)


@dataclass
class Prepared:
    rig: Rig
    before: int

    @property
    def folder(self) -> Path:
        return self.rig.data_dir / "raw" / CRITERIA_ID

    def groups(self) -> Any:
        return json.loads((self.folder / "criteria_groups.json").read_text(encoding="utf-8"))

    def zones(self) -> gpd.GeoDataFrame:
        return gpd.read_file(self.folder / "criteria.gpkg", layer="zones")

    def manifest(self) -> Manifest:
        manifest = read_manifest(self.folder / MANIFEST_FILENAME)
        assert manifest is not None
        return manifest

    def requests(self) -> list[str]:
        """경계·속성을 받은 뒤에 보낸 요청의 종류."""
        return [seen.kind for seen in self.rig.server.seen[self.before :]]

    def serve(self, rows: Sequence[Row], **options: Any) -> None:
        self.rig.server.criteria_zip = criteria_zip(rows, **options)


@pytest.fixture
def prepared(tmp_path: Path) -> Iterator[Prepared]:
    rig = make_rig(tmp_path, build_world())
    fetch_boundary(rig.new_run())
    fetch_attributes(rig.new_run())
    rig.server.criteria_zip = criteria_zip(default_rows())
    yield Prepared(rig, len(rig.server.seen))
    rig.close()


def failed(rows: Sequence[Row], prepared: Prepared, **options: Any) -> list[QualityCheck]:
    """실패해야 하는 ZIP을 받아 실패한 검사를 돌려준다. 결과는 저장되지 않는다."""
    prepared.serve(rows, **options)
    with pytest.raises(QualityFailedError) as failure:
        fetch_criteria(prepared.rig.new_run())
    assert not (prepared.folder / "source.zip").exists()
    assert not (prepared.folder / "criteria.gpkg").exists()
    assert not (prepared.folder / MANIFEST_FILENAME).exists()
    return [check for check in failure.value.checks if check.status == "fail"]


def test_fetch_keeps_one_zone_for_each_group_and_zone_name(prepared: Prepared) -> None:
    outcome = fetch_criteria(prepared.rig.new_run())

    assert (outcome.state, outcome.record_count) == ("fetched", 4)
    assert prepared.requests() == ["criteria"]
    sent = prepared.rig.server.seen[-1]
    assert sent.url == criteria_url()
    assert sent.query["tab"] == "2"
    zones = prepared.zones()
    assert zones.crs is not None
    assert zones.crs.to_epsg() == 5179
    assert list(zones.columns) == ["zone_id", "group_code", "zone_name", "zone_class", "geometry"]
    assert zones["zone_id"].tolist() == [f"{FIRST}-1", f"{FIRST}-2", f"{FIRST}-2-1", f"{SECOND}-3"]
    assert zones["zone_name"].tolist() == ["1구역", "2구역", "2-1구역", "3구역"]
    assert zones["zone_class"].tolist() == [1, 2, 2, 3]
    assert set(zones.geom_type) == {"MultiPolygon"}
    assert zones.geometry.iloc[0].equals(area(0))
    document = prepared.groups()
    assert list(document) == ["schema_version", "groups"]
    assert document["schema_version"] == 1
    first, second = document["groups"]
    assert list(first) == ["group_code", "zone_ids", "heritages"]
    assert first["group_code"] == FIRST
    assert first["zone_ids"] == [f"{FIRST}-1", f"{FIRST}-2", f"{FIRST}-2-1"]
    assert first["heritages"] == [
        {
            "name": listed(code),
            "designation_name": "시험용",
            "address": "경상북도 경주시",
            "heritage_code": code,
        }
        for code in (C1, C2)
    ]
    assert [h["heritage_code"] for h in second["heritages"]] == [None, C3]
    manifest = prepared.manifest()
    assert manifest.counts == {"zones": 4, "groups": 2}
    checks = {check.check_id: check for check in manifest.quality}
    assert {check_id: check.status for check_id, check in checks.items()} == {
        "single_layer": "pass",
        "required_fields": "pass",
        "crs": "pass",
        "not_empty": "pass",
        "group_consistency": "pass",
        "zone_name": "pass",
        "geometry_valid": "pass",
        "bounds": "pass",
        "heritage_code": "warn",
        "boundary_criteria": "pass",
        "count_change": "pass",
    }
    assert (checks["heritage_code"].value, checks["heritage_code"].items) == (1, [SECOND])
    assert checks["boundary_criteria"].items == []
    assert manifest.details["source_rows"] == 8
    assert manifest.details["unmatched_heritages"] == [
        f"{SECOND}: 시험용 목록에 없는 유산 (시험용)"
    ]
    assert [entry.path for entry in manifest.files] == [
        "source.zip",
        "criteria.gpkg",
        "criteria_groups.json",
    ]
    assert manifest.files[0].origin == "downloaded"
    assert not changed_files(manifest, prepared.folder)
    assert_checks_translate(manifest.quality)


def test_boundary_heritages_without_criteria_are_listed_without_a_warning(
    prepared: Prepared,
) -> None:
    prepared.serve([row for row in default_rows() if row.name != listed(C2)])

    fetch_criteria(prepared.rig.new_run())

    check = {c.check_id: c for c in prepared.manifest().quality}["boundary_criteria"]
    assert (check.status, check.value, check.items) == ("pass", 1, [C2])
    assert prepared.manifest().details["boundary_heritages_without_criteria"] == [
        {"code": C2, "name": listed(C2)}
    ]
    assert_checks_translate(prepared.manifest().quality)


def test_a_second_run_sends_nothing_and_a_rebuild_gives_the_same_contents(
    prepared: Prepared,
) -> None:
    fetch_criteria(prepared.rig.new_run())
    groups = (prepared.folder / "criteria_groups.json").read_bytes()
    zones = prepared.zones()

    skipped = fetch_criteria(prepared.rig.new_run())
    (prepared.folder / "criteria.gpkg").unlink()
    rebuilt = fetch_criteria(prepared.rig.new_run())

    assert (skipped.state, rebuilt.state) == ("skipped", "rebuilt")
    assert prepared.requests() == ["criteria"]
    assert (prepared.folder / "criteria_groups.json").read_bytes() == groups
    pd.testing.assert_frame_equal(
        prepared.zones().drop(columns="geometry"), zones.drop(columns="geometry")
    )
    assert prepared.zones().geometry.to_wkb().tolist() == zones.geometry.to_wkb().tolist()


def test_force_downloads_the_archive_again(prepared: Prepared) -> None:
    fetch_criteria(prepared.rig.new_run())

    outcome = fetch_criteria(prepared.rig.new_run(force=True))

    assert outcome.state == "fetched"
    assert prepared.requests() == ["criteria", "criteria"]


def test_a_refused_request_saves_nothing(prepared: Prepared) -> None:
    prepared.rig.server.refuse_from = prepared.before + 1

    with pytest.raises(SourceRefusedError):
        fetch_criteria(prepared.rig.new_run())

    assert prepared.requests() == ["criteria"]
    assert not list(prepared.folder.glob("source.zip*"))
    assert not (prepared.folder / MANIFEST_FILENAME).exists()


def test_a_broken_archive_saves_nothing(prepared: Prepared) -> None:
    prepared.rig.server.criteria_zip = b"PK\x03\x04 broken"

    with pytest.raises(InvalidDownloadError, match="ZIP"):
        fetch_criteria(prepared.rig.new_run())

    assert not list(prepared.folder.glob("source.zip*"))


def test_an_archive_without_rows_fails(prepared: Prepared) -> None:
    checks = failed([], prepared)

    assert [check.check_id for check in checks] == ["not_empty"]
    assert_checks_translate(checks)


def test_an_unknown_zone_name_fails(prepared: Prepared) -> None:
    rows = [replace(row, zone="6구역") if row.group == SECOND else row for row in default_rows()]

    checks = failed(rows, prepared)

    assert [(c.check_id, c.value, c.items) for c in checks] == [("zone_name", 1, [SECOND])]
    assert any("6구역" in message for message in prepared.rig.reporter.warnings)
    assert_checks_translate(checks)


@pytest.mark.parametrize(
    "changed",
    [
        # 한 유산에만 구역 하나가 없다.
        lambda rows: rows[:5] + rows[6:],
        # 같은 (묶음, 구역)의 도형이 유산마다 다르다.
        lambda rows: [replace(rows[0], shape=area(7)), *rows[1:]],
    ],
)
def test_a_group_that_differs_between_heritages_fails(prepared: Prepared, changed: Any) -> None:
    checks = failed(changed(default_rows()), prepared)

    assert [(c.check_id, c.items) for c in checks] == [("group_consistency", [FIRST])]
    assert_checks_translate(checks)


def test_two_layers_fail_without_reading_them(prepared: Prepared) -> None:
    checks = failed(default_rows(), prepared, layers=(LAYER, "시험용층"))

    assert [(c.check_id, c.value) for c in checks] == [("single_layer", 2)]
    assert_checks_translate(checks)


def test_a_missing_column_fails(prepared: Prepared) -> None:
    checks = failed(default_rows(), prepared, drop_column="지정종목")

    assert [(c.check_id, c.items) for c in checks] == [("required_fields", ["designation_name"])]
    assert_checks_translate(checks)


def test_an_empty_group_number_or_zone_name_fails(prepared: Prepared) -> None:
    rows = default_rows()
    rows[0] = replace(rows[0], group=None)
    rows[1] = replace(rows[1], zone="  ")

    checks = failed(rows, prepared)

    assert [(c.check_id, c.value) for c in checks] == [("required_fields", 2)]
    assert_checks_translate(checks)


def test_another_coordinate_system_fails(prepared: Prepared) -> None:
    checks = failed(default_rows(), prepared, crs="EPSG:5186")

    assert [check.check_id for check in checks] == ["crs"]
    assert_checks_translate(checks)


def test_invalid_shapes_and_shapes_outside_the_city_are_warned(prepared: Prepared) -> None:
    bowtie = Polygon([(1_153_000, 1_760_000), (1_153_100, 1_760_100), (1_153_100, 1_760_000),
                      (1_153_000, 1_760_100)])  # fmt: skip
    rows = [
        Row(FIRST, listed(C1), "1구역", bowtie),
        Row(SECOND, listed(C3), "2구역", box(900_000, 1_500_000, 900_100, 1_500_100)),
    ]
    prepared.serve(rows)

    fetch_criteria(prepared.rig.new_run())

    checks = {c.check_id: c for c in prepared.manifest().quality}
    assert (checks["geometry_valid"].status, checks["bounds"].status) == ("warn", "warn")
    assert checks["geometry_valid"].items[0].startswith(f"{FIRST}-1 (zones): ")
    assert checks["bounds"].items == [f"{SECOND}-2 (zones)"]
    assert_checks_translate(prepared.manifest().quality)


def test_the_boundary_and_the_list_must_be_downloaded_first(tmp_path: Path) -> None:
    rig = make_rig(tmp_path, build_world())

    with pytest.raises(PrerequisiteError, match="chigis fetch --only khs_designated_boundary"):
        fetch_criteria(rig.new_run())
    fetch_boundary(rig.new_run())
    sent = len(rig.server.seen)
    with pytest.raises(PrerequisiteError, match="chigis fetch --only khs_heritage_attributes"):
        fetch_criteria(rig.new_run())

    assert len(rig.server.seen) == sent
    rig.close()


@pytest.mark.parametrize(
    "written",
    ["시험용 동무.서무", "시험용 동무·서무", "시험용동무‧서무", " 시험용  동무 · 서무 "],
)
def test_names_match_ignoring_spaces_and_middle_dots(written: str) -> None:
    assert match_key(written, "보 물") == match_key("시험용 동무·서무", "보물")


def test_an_ambiguous_or_unknown_name_gets_no_code() -> None:
    items = [
        ListItem(C1, "경주시", None, "시험용 탑", "보물"),
        ListItem(C2, "경주시", None, "시험용 탑", "보물"),
        ListItem(C3, "경주시", None, "시험용 탑", "국보"),
    ]
    source = criteria_zip(
        [
            Row(FIRST, "시험용 탑", "1구역", area(0), designation="보물"),
            Row(SECOND, "시험용 탑", "1구역", area(1), designation="국보"),
        ]
    )
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "source.zip"
        path.write_bytes(source)
        rows = read_criteria_zip(path).rows

    groups = build_groups(rows, heritage_index(items))

    assert [g["heritages"][0]["heritage_code"] for g in groups] == [None, C3]


def test_zone_order_is_by_number() -> None:
    names = ["2-10구역", "3구역", "2구역", "1구역", "2-2구역"]

    assert sorted(names, key=zone_order) == ["1구역", "2구역", "2-2구역", "2-10구역", "3구역"]

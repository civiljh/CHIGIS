"""`osm_gyeongju` 수집: 기본은 저장소의 스냅샷, `--force`만 Overpass에서 새로 받는다."""

import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import httpx
import pytest
from shapely.geometry import box

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.config import REPO_ROOT
from chigis.ingest.context import FetchContext
from chigis.ingest.errors import FetchError, QualityFailedError, SnapshotError, SourceRefusedError
from chigis.ingest.http import PoliteClient
from chigis.ingest.osm_gyeongju import fetch_osm
from chigis.ingest.osm_model import OsmData
from chigis.ingest.osm_overpass import parse_boundary, parse_waterways
from chigis.ingest.osm_snapshot import (
    BOUNDARY_NAME,
    README_NAME,
    WATERWAYS_NAME,
    read_snapshot,
    snapshot_digests,
    snapshot_folder,
    write_snapshot,
)
from tests.data_support import FIXED_NOW, FakeClock, RecordingReporter
from tests.ingest import osm_support as support
from tests.ingest.osm_support import FakeOverpass

OSM_ID = "osm_gyeongju"


@dataclass
class OsmRig:
    clock: FakeClock
    server: FakeOverpass
    data_dir: Path
    reporter: RecordingReporter = field(default_factory=RecordingReporter)
    clients: list[PoliteClient] = field(default_factory=list)

    def new_run(self, *, force: bool = False) -> FetchContext:
        client = PoliteClient(
            transport=httpx.MockTransport(self.server),
            clock=self.clock.monotonic,
            sleep=self.clock.sleep,
            now=lambda: FIXED_NOW,
        )
        self.clients.append(client)
        return FetchContext(
            data_dir=self.data_dir,
            client=client,
            reporter=self.reporter,
            tool_version="0.0-test",
            force=force,
        )

    @property
    def folder(self) -> Path:
        return self.data_dir / "raw" / OSM_ID

    @property
    def snapshot(self) -> Path:
        return snapshot_folder(self.data_dir)


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[OsmRig]:
    clock = FakeClock()
    made = OsmRig(clock=clock, server=FakeOverpass(clock), data_dir=tmp_path / "data")
    yield made
    for client in made.clients:
        client.close()


def make_data(waterway_count: int = 1_005) -> OsmData:
    elements = support.waterway_elements(waterway_count)
    return OsmData(
        boundary=parse_boundary(support.boundary_response(), support.BOUNDARY_QUERY, FIXED_NOW),
        waterways=parse_waterways(
            support.waterways_response(elements), support.WATERWAYS_QUERY, FIXED_NOW
        ),
    )


def put_snapshot(rig: OsmRig, waterway_count: int = 1_005) -> None:
    write_snapshot(rig.snapshot, make_data(waterway_count))


def manifest_of(rig: OsmRig) -> Manifest:
    manifest = read_manifest(rig.folder / MANIFEST_FILENAME)
    assert manifest is not None
    return manifest


def files_in(folder: Path) -> list[str]:
    if not folder.exists():
        return []
    return sorted(path.name for path in folder.iterdir())


def test_the_snapshot_alone_builds_the_outputs_without_any_request(rig: OsmRig) -> None:
    put_snapshot(rig)

    outcome = fetch_osm(rig.new_run())

    assert (outcome.state, outcome.record_count, outcome.requests) == ("rebuilt", 1_006, 0)
    assert rig.server.queries == []
    assert files_in(rig.folder) == ["boundary.gpkg", "manifest.json", "waterways.gpkg"]
    boundary = gpd.read_file(rig.folder / "boundary.gpkg", layer="boundary")
    assert boundary.crs is not None
    assert boundary.crs.to_epsg() == 5179
    assert list(boundary.columns) == ["name", "osm_id", "geometry"]
    assert list(boundary.geom_type) == ["MultiPolygon"]
    assert boundary.geometry.is_valid.all()
    assert 1_350 < boundary.geometry.area.sum() / 1e6 < 1_450
    waterways = gpd.read_file(rig.folder / "waterways.gpkg", layer="waterways")
    assert waterways.crs is not None
    assert waterways.crs.to_epsg() == 5179
    assert list(waterways.columns) == ["osm_id", "kind", "name", "geometry"]
    assert set(waterways.geom_type) == {"LineString"}
    assert len(waterways) == 1_005
    assert list(waterways["name"].dropna()) == ["형산강", "남천", "북천"]


def test_the_manifest_records_where_the_data_came_from(rig: OsmRig) -> None:
    put_snapshot(rig)

    fetch_osm(rig.new_run())

    manifest = manifest_of(rig)
    assert manifest.details["origin"] == "snapshot"
    assert manifest.details["fallback_reason"] is None
    assert manifest.details["boundary"] == {
        "osm_base_timestamp": support.BOUNDARY_TIME,
        "retrieved_at": "2026-12-19T03:00:00Z",
        "query": support.BOUNDARY_QUERY,
    }
    waterways = manifest.details["waterways"]
    assert isinstance(waterways, dict)
    assert waterways["osm_base_timestamp"] == support.WATERWAYS_TIME
    assert manifest.details["waterway_counts"] == {"river": 335, "stream": 336, "canal": 334}
    assert manifest.inputs == snapshot_digests(rig.snapshot)
    assert [entry.path for entry in manifest.files] == ["boundary.gpkg", "waterways.gpkg"]
    assert {entry.role for entry in manifest.files} == {"derived"}
    assert changed_files(manifest, rig.folder) == []
    assert manifest.retrieved_at == FIXED_NOW
    assert manifest.record_count == 1_006
    assert manifest.counts == {"boundary": 1, "waterways": 1_005}
    assert [check.check_id for check in manifest.quality if check.status == "fail"] == []
    assert any("ODbL" in note for note in manifest.notes)


def test_a_second_run_does_nothing(rig: OsmRig) -> None:
    put_snapshot(rig)
    fetch_osm(rig.new_run())
    before = {path.name: path.read_bytes() for path in rig.folder.iterdir()}

    outcome = fetch_osm(rig.new_run())

    assert (outcome.state, outcome.record_count, outcome.requests) == ("skipped", 1_006, 0)
    assert rig.server.queries == []
    assert {path.name: path.read_bytes() for path in rig.folder.iterdir()} == before


def test_a_changed_snapshot_or_a_damaged_output_is_built_again(rig: OsmRig) -> None:
    put_snapshot(rig)
    fetch_osm(rig.new_run())

    put_snapshot(rig, 1_010)
    updated = fetch_osm(rig.new_run())
    (rig.folder / "waterways.gpkg").write_bytes(b"damaged")
    repaired = fetch_osm(rig.new_run())

    assert (updated.state, updated.record_count) == ("rebuilt", 1_011)
    assert (repaired.state, repaired.record_count) == ("rebuilt", 1_011)
    assert changed_files(manifest_of(rig), rig.folder) == []
    assert rig.server.queries == []


def test_without_a_snapshot_the_default_run_asks_nobody_and_says_what_to_do(
    rig: OsmRig,
) -> None:
    with pytest.raises(SnapshotError, match="--force"):
        fetch_osm(rig.new_run())

    assert rig.server.queries == []
    assert not (rig.folder / MANIFEST_FILENAME).exists()


def test_force_asks_both_queries_and_writes_the_snapshot(rig: OsmRig) -> None:
    outcome = fetch_osm(rig.new_run(force=True))

    assert (outcome.state, outcome.record_count, outcome.requests) == ("fetched", 1_006, 2)
    assert rig.server.queries == [support.BOUNDARY_QUERY, support.WATERWAYS_QUERY]
    assert rig.server.starts[1] - rig.server.starts[0] >= 10.0
    assert files_in(rig.snapshot) == sorted([BOUNDARY_NAME, WATERWAYS_NAME, README_NAME])
    assert read_snapshot(rig.snapshot).record_count == 1_006
    assert support.BOUNDARY_TIME in (rig.snapshot / README_NAME).read_text(encoding="utf-8")
    manifest = manifest_of(rig)
    assert manifest.details["origin"] == "live"
    assert manifest.inputs == snapshot_digests(rig.snapshot)
    assert manifest.retrieved_at == FIXED_NOW
    assert files_in(rig.folder) == ["boundary.gpkg", "manifest.json", "waterways.gpkg"]


def test_force_replaces_an_older_snapshot_and_counts_the_saved_files(rig: OsmRig) -> None:
    put_snapshot(rig, 1_002)
    context = rig.new_run(force=True)

    outcome = fetch_osm(context)

    assert outcome.record_count == 1_006
    assert read_snapshot(rig.snapshot).record_count == 1_006
    assert context.stats.saved_files == 2


def test_the_live_and_the_snapshot_route_give_the_same_outputs(rig: OsmRig) -> None:
    fetch_osm(rig.new_run(force=True))
    live = gpd.read_file(rig.folder / "waterways.gpkg", layer="waterways")
    shutil.rmtree(rig.folder)

    fetch_osm(rig.new_run())

    again = gpd.read_file(rig.folder / "waterways.gpkg", layer="waterways")
    assert again.equals(live)


def test_a_502_followed_by_success_is_a_live_result(rig: OsmRig) -> None:
    put_snapshot(rig)
    rig.server.statuses = [502]

    outcome = fetch_osm(rig.new_run(force=True))

    assert (outcome.state, outcome.requests) == ("fetched", 3)
    assert 40.0 in rig.clock.sleeps
    assert manifest_of(rig).details["origin"] == "live"


@pytest.mark.parametrize("status", [403, 429])
def test_a_refusal_stops_at_once_without_using_the_snapshot(rig: OsmRig, status: int) -> None:
    put_snapshot(rig)
    before = snapshot_digests(rig.snapshot)
    rig.server.statuses = [status]

    with pytest.raises(SourceRefusedError) as caught:
        fetch_osm(rig.new_run(force=True))

    assert caught.value.label == "Overpass API"
    assert rig.server.queries == [support.BOUNDARY_QUERY]
    assert snapshot_digests(rig.snapshot) == before
    assert not (rig.folder / MANIFEST_FILENAME).exists()
    assert not (rig.folder / "boundary.gpkg").exists()


def test_a_server_that_keeps_failing_leaves_the_snapshot_to_stand_in(rig: OsmRig) -> None:
    put_snapshot(rig)
    before = snapshot_digests(rig.snapshot)
    rig.server.statuses = [502, 504, 502, 502]

    outcome = fetch_osm(rig.new_run(force=True))

    assert (outcome.state, outcome.record_count, outcome.requests) == ("rebuilt", 1_006, 4)
    # 경계를 받지 못하면 하천은 묻지 않는다.
    assert rig.server.queries == [support.BOUNDARY_QUERY] * 4
    assert snapshot_digests(rig.snapshot) == before
    warning = "\n".join(rig.reporter.warnings)
    assert "스냅샷" in warning
    assert "HTTP 502" in warning
    manifest = manifest_of(rig)
    assert manifest.details["origin"] == "snapshot"
    assert "HTTP 502" in str(manifest.details["fallback_reason"])


@pytest.mark.parametrize(
    "broken",
    [
        support.boundary_response(support.boundary_members(support.rectangle_ways()[:3])),
        support.overpass_json([], remark="runtime error: Query timed out"),
        b"<html>busy</html>",
    ],
    ids=["닫히지 않는 경계", "remark", "JSON 아님"],
)
def test_an_unusable_live_boundary_falls_back_to_the_snapshot(rig: OsmRig, broken: bytes) -> None:
    put_snapshot(rig)
    rig.server.boundary = broken

    outcome = fetch_osm(rig.new_run(force=True))

    assert outcome.state == "rebuilt"
    assert rig.server.queries == [support.BOUNDARY_QUERY]
    assert manifest_of(rig).details["origin"] == "snapshot"
    assert any("스냅샷" in message for message in rig.reporter.warnings)


def test_a_live_result_that_fails_quality_keeps_the_snapshot(rig: OsmRig) -> None:
    put_snapshot(rig)
    before = snapshot_digests(rig.snapshot)
    rig.server.waterways = support.waterways_response(support.waterway_elements(10))

    outcome = fetch_osm(rig.new_run(force=True))

    assert (outcome.state, outcome.record_count) == ("rebuilt", 1_006)
    assert snapshot_digests(rig.snapshot) == before
    assert any("waterway_count" in message for message in rig.reporter.warnings)
    assert "waterway_count" in str(manifest_of(rig).details["fallback_reason"])


@pytest.mark.parametrize(
    ("statuses", "boundary", "error"),
    [
        ([502, 502, 502, 502], None, FetchError),
        ([], b"<html>busy</html>", Exception),
    ],
)
def test_without_a_snapshot_a_failed_force_run_is_an_error(
    rig: OsmRig, statuses: list[int], boundary: bytes | None, error: type[Exception]
) -> None:
    rig.server.statuses = statuses
    if boundary is not None:
        rig.server.boundary = boundary

    with pytest.raises(error):
        fetch_osm(rig.new_run(force=True))

    assert files_in(rig.snapshot) == []
    assert not (rig.folder / MANIFEST_FILENAME).exists()


def test_a_snapshot_that_fails_quality_saves_nothing(rig: OsmRig) -> None:
    put_snapshot(rig, 10)

    with pytest.raises(QualityFailedError) as caught:
        fetch_osm(rig.new_run())

    assert any(c.check_id == "waterway_count" and c.status == "fail" for c in caught.value.checks)
    assert files_in(rig.folder) == []


def test_the_heritage_boundary_is_used_for_the_overlap_check(rig: OsmRig) -> None:
    put_snapshot(rig)
    heritage = rig.data_dir / "raw" / "khs_designated_boundary"
    heritage.mkdir(parents=True)
    inside, outside = (
        box(1_150_000, 1_760_000, 1_150_100, 1_760_100),
        box(900_000, 1_900_000, 900_100, 1_900_100),
    )
    gpd.GeoDataFrame(
        {"heritage_code": ["11900000000000137", "11900000000000237"], "name": ["가", "나"]},
        geometry=[inside, outside],
        crs=5179,
    ).to_file(heritage / "boundary.gpkg", layer="boundary", driver="GPKG")

    fetch_osm(rig.new_run())

    check = next(c for c in manifest_of(rig).quality if c.check_id == "heritage_inside_boundary")
    assert check.status == "warn"
    assert check.items == ["11900000000000237 (나)"]


def test_an_unreadable_heritage_boundary_is_reported_not_passed(rig: OsmRig) -> None:
    put_snapshot(rig)
    heritage = rig.data_dir / "raw" / "khs_designated_boundary"
    heritage.mkdir(parents=True)
    (heritage / "boundary.gpkg").write_bytes(b"not a geopackage")

    fetch_osm(rig.new_run())

    check = next(c for c in manifest_of(rig).quality if c.check_id == "heritage_inside_boundary")
    assert check.status == "warn"
    assert "검사하지 못했습니다" in check.message
    assert any("국가유산" in message for message in rig.reporter.warnings)


def test_the_committed_snapshot_builds_the_boundary_and_the_waterways(rig: OsmRig) -> None:
    source = REPO_ROOT / "data" / "snapshots" / OSM_ID
    shutil.copytree(source, rig.snapshot)

    outcome = fetch_osm(rig.new_run())

    assert outcome.state == "rebuilt"
    assert rig.server.queries == []
    boundary = gpd.read_file(rig.folder / "boundary.gpkg", layer="boundary")
    waterways = gpd.read_file(rig.folder / "waterways.gpkg", layer="waterways")
    assert len(boundary) == 1
    assert 1_350 <= boundary.geometry.area.sum() / 1e6 <= 1_450
    assert len(waterways) >= 1_000
    assert {"형산강", "남천", "북천"} <= set(waterways["name"].dropna())
    assert outcome.quality_summary["fail"] == 0

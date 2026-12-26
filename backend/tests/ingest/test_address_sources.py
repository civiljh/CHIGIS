"""주소 찾기의 세 자료를 `data/raw/`로 옮기기. 모두 지어낸 자료다."""

import json
from pathlib import Path

import pytest

from chigis.address import snapshot_files as files
from chigis.address.records import BuildingRow
from chigis.catalog.manifest import read_manifest
from chigis.ingest.address_sources import fetch_buildings, fetch_juso, fetch_roads
from chigis.ingest.context import DatasetOutcome
from chigis.ingest.errors import QualityFailedError, SnapshotError
from tests.address import support


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    support.write_snapshots(data)
    support.write_boundary(data)
    return data


def raw(data_dir: Path, dataset_id: str) -> Path:
    return data_dir / "raw" / dataset_id


def states(outcomes: list[DatasetOutcome]) -> list[str]:
    return [outcome.state for outcome in outcomes]


def test_the_snapshot_is_checked_and_copied(data_dir: Path) -> None:
    outcomes = support.fetch_sources(data_dir)

    assert states(outcomes) == ["rebuilt"] * 3
    assert [o.record_count for o in outcomes] == [
        len(support.ADDRESSES),
        len(support.BUILDINGS),
        len(support.LINES) + len(support.HOUSES),
    ]
    assert all(not o.attention for o in outcomes)
    for dataset_id, names in files.FILES.items():
        folder = raw(data_dir, dataset_id)
        source = files.snapshot_folder(data_dir, dataset_id)
        assert [(folder / n).read_bytes() for n in names] == [
            (source / n).read_bytes() for n in names
        ]
        manifest = read_manifest(folder / "manifest.json")
        assert manifest is not None
        assert manifest.retrieved_at == support.RETRIEVED_AT
        assert manifest.inputs == files.snapshot_digests(data_dir, dataset_id)
        assert [f.path for f in manifest.files] == list(names)
        assert "원본은 자동으로 받지 않습니다" in manifest.notes[0]


def test_a_second_run_skips_and_force_rebuilds_from_the_snapshot(data_dir: Path) -> None:
    support.fetch_sources(data_dir)

    assert states(support.fetch_sources(data_dir)) == ["skipped"] * 3
    forced = support.fetch_sources(data_dir, force=True)
    assert states(forced) == ["rebuilt"] * 3


def test_a_changed_snapshot_or_file_is_made_again(data_dir: Path) -> None:
    support.fetch_sources(data_dir)
    (raw(data_dir, files.JUSO_ID) / files.NAMES_NAME).write_bytes(b"{}")
    support.write_snapshots(data_dir, houses=support.HOUSES[:1])

    outcomes = support.fetch_sources(data_dir)

    assert states(outcomes) == ["rebuilt", "skipped", "rebuilt"]


def test_a_missing_snapshot_is_explained(data_dir: Path) -> None:
    (files.snapshot_folder(data_dir, files.SBIZ_ID) / files.BUILDINGS_NAME).unlink()

    with pytest.raises(SnapshotError, match="sbiz_building_points"):
        fetch_buildings(support.context(data_dir))


def test_a_broken_snapshot_names_the_file_and_keeps_the_copy(data_dir: Path) -> None:
    support.fetch_sources(data_dir)
    before = (raw(data_dir, files.JUSO_ID) / files.ADDRESSES_NAME).read_bytes()
    (files.snapshot_folder(data_dir, files.JUSO_ID) / files.ADDRESSES_NAME).write_bytes(b"x")

    with pytest.raises(SnapshotError, match=r"juso_addresses.*addresses\.csv\.gz"):
        fetch_juso(support.context(data_dir))

    assert (raw(data_dir, files.JUSO_ID) / files.ADDRESSES_NAME).read_bytes() == before


def test_a_quality_failure_stops_before_saving(data_dir: Path) -> None:
    support.fetch_sources(data_dir)
    before = (raw(data_dir, files.SBIZ_ID) / files.BUILDINGS_NAME).read_bytes()
    unknown = BuildingRow(support.A, 0, 999, 0, 129.2, 35.84, 1)
    support.write_snapshots(data_dir, buildings=[unknown])

    with pytest.raises(QualityFailedError, match="buildings_refer"):
        fetch_buildings(support.context(data_dir))

    assert (raw(data_dir, files.SBIZ_ID) / files.BUILDINGS_NAME).read_bytes() == before


def test_without_the_address_list_or_city_checks_are_skipped(tmp_path: Path) -> None:
    data = tmp_path / "data"
    support.write_snapshots(data)

    buildings = fetch_buildings(support.context(data))
    roads = fetch_roads(support.context(data))

    for outcome in (buildings, roads):
        assert outcome.quality_summary["fail"] == 0
        assert outcome.quality_summary["warn"] == 2
    manifest = read_manifest(raw(data, files.ROADS_ID) / "manifest.json")
    assert manifest is not None
    skipped = [check.message for check in manifest.quality if check.status == "warn"]
    assert all(message.startswith("검사하지 못했습니다") for message in skipped)


def test_a_broken_city_boundary_skips_the_check(data_dir: Path) -> None:
    (raw(data_dir, "osm_gyeongju") / "boundary.gpkg").write_bytes(b"not a geopackage")

    outcome = support.fetch_sources(data_dir)[1]

    assert outcome.quality_summary["warn"] == 1
    assert "buildings_inside" in outcome.attention[0]


def test_the_manifest_is_valid_json(data_dir: Path) -> None:
    support.fetch_sources(data_dir)

    text = (raw(data_dir, files.ROADS_ID) / "manifest.json").read_text(encoding="utf-8")

    assert json.loads(text)["counts"] == {"roads": 4, "houses": 3}

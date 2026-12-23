"""저장소에 두는 OSM 스냅샷(GeoJSON)의 쓰기와 읽기."""

import gzip
import json
import re
from pathlib import Path
from typing import Any

import pytest

from chigis.ingest import osm_snapshot
from chigis.ingest.errors import SnapshotError
from chigis.ingest.osm_model import OsmData
from chigis.ingest.osm_overpass import parse_boundary, parse_waterways
from chigis.ingest.osm_snapshot import (
    BOUNDARY_NAME,
    README_NAME,
    WATERWAYS_NAME,
    has_snapshot,
    read_snapshot,
    snapshot_digests,
    snapshot_folder,
    write_snapshot,
)
from tests.data_support import FIXED_NOW
from tests.ingest import osm_support as support


def make_data(waterway_count: int = 6, *, degenerate: bool = False) -> OsmData:
    elements = support.waterway_elements(waterway_count)
    if degenerate:
        elements.append(support.way_element(5, [(129.1, 35.7), (129.1, 35.7)]))
    return OsmData(
        boundary=parse_boundary(support.boundary_response(), support.BOUNDARY_QUERY, FIXED_NOW),
        waterways=parse_waterways(
            support.waterways_response(elements), support.WATERWAYS_QUERY, FIXED_NOW
        ),
    )


def load(folder: Path, name: str) -> dict[str, Any]:
    raw = (folder / name).read_bytes()
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
    document: dict[str, Any] = json.loads(raw)
    return document


def rewrite(folder: Path, name: str, document: dict[str, Any]) -> None:
    raw = json.dumps(document, ensure_ascii=False).encode("utf-8")
    (folder / name).write_bytes(gzip.compress(raw) if name.endswith(".gz") else raw)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    target = tmp_path / "data" / "snapshots" / "osm_gyeongju"
    write_snapshot(target, make_data(degenerate=True))
    return target


def test_the_snapshot_folder_is_under_the_data_folder(tmp_path: Path) -> None:
    assert snapshot_folder(tmp_path) == tmp_path / "snapshots" / "osm_gyeongju"


def test_what_is_written_is_read_back_unchanged(folder: Path) -> None:
    original = make_data(degenerate=True)

    restored = read_snapshot(folder)

    assert restored.boundary.osm_id == original.boundary.osm_id
    assert restored.boundary.name == original.boundary.name
    assert restored.boundary.geometry.equals_exact(original.boundary.geometry, 0.0)
    assert restored.boundary.stamp == original.boundary.stamp
    assert restored.waterways.stamp == original.waterways.stamp
    assert restored.waterways.dropped_degenerate == 1
    assert [(w.osm_id, w.kind, w.name) for w in restored.waterways.items] == [
        (w.osm_id, w.kind, w.name) for w in original.waterways.items
    ]
    for before, after in zip(original.waterways.items, restored.waterways.items, strict=True):
        assert after.geometry.equals_exact(before.geometry, 0.0)
    assert restored.record_count == 7


def test_the_three_files_have_the_agreed_shape(folder: Path) -> None:
    assert sorted(path.name for path in folder.iterdir()) == sorted(
        [BOUNDARY_NAME, WATERWAYS_NAME, README_NAME]
    )
    boundary = load(folder, BOUNDARY_NAME)
    assert boundary["type"] == "FeatureCollection"
    assert boundary["snapshot"] == {
        "dataset_id": "osm_gyeongju",
        "osm_base_timestamp": support.BOUNDARY_TIME,
        "retrieved_at": "2026-12-19T03:00:00Z",
        "query": support.BOUNDARY_QUERY,
        "license": "ODbL 1.0",
        "attribution": "© OpenStreetMap contributors",
    }
    (feature,) = boundary["features"]
    assert feature["geometry"]["type"] == "MultiPolygon"
    assert feature["properties"] == {"osm_id": 7740688, "name": "시험용 시"}
    waterways = load(folder, WATERWAYS_NAME)
    assert waterways["snapshot"]["osm_base_timestamp"] == support.WATERWAYS_TIME
    assert waterways["snapshot"]["query"] == support.WATERWAYS_QUERY
    assert waterways["snapshot"]["dropped_degenerate"] == 1
    assert len(waterways["features"]) == 6
    assert waterways["features"][0]["properties"] == {
        "osm_id": 900_000,
        "kind": "river",
        "name": "형산강",
    }
    assert waterways["features"][0]["geometry"]["type"] == "LineString"


def test_coordinates_are_stored_with_at_most_six_decimals(folder: Path) -> None:
    for name in (BOUNDARY_NAME, WATERWAYS_NAME):
        raw = (folder / name).read_bytes()
        text = (gzip.decompress(raw) if name.endswith(".gz") else raw).decode("utf-8")
        decimals = [len(number) for number in re.findall(r"\d+\.(\d+)", text)]
        assert decimals
        assert max(decimals) <= 6


def test_the_same_data_gives_the_same_bytes(folder: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    write_snapshot(other, make_data(degenerate=True))

    for name in (BOUNDARY_NAME, WATERWAYS_NAME, README_NAME):
        assert (other / name).read_bytes() == (folder / name).read_bytes(), name


def test_gzip_header_carries_no_time_or_file_name(folder: Path) -> None:
    header = (folder / WATERWAYS_NAME).read_bytes()[:10]

    assert header[:2] == b"\x1f\x8b"
    assert header[3] == 0  # flags: 파일 이름 없음
    assert header[4:8] == b"\x00\x00\x00\x00"  # mtime 0


def test_the_readme_states_source_licence_time_and_extraction(folder: Path) -> None:
    text = (folder / README_NAME).read_text(encoding="utf-8")

    assert "Overpass API" in text
    assert "ODbL" in text
    assert "1.0" in text
    assert "© OpenStreetMap contributors" in text
    assert "timestamp_osm_base" in text
    assert support.BOUNDARY_TIME in text
    assert support.WATERWAYS_TIME in text
    assert support.BOUNDARY_QUERY in text
    assert support.WATERWAYS_QUERY in text
    assert load(folder, BOUNDARY_NAME)["snapshot"]["osm_base_timestamp"] in text


def test_has_snapshot_needs_both_data_files(folder: Path) -> None:
    assert has_snapshot(folder)

    (folder / WATERWAYS_NAME).unlink()

    assert not has_snapshot(folder)
    assert not has_snapshot(folder / "nowhere")


def test_digests_change_when_a_file_changes(folder: Path) -> None:
    before = snapshot_digests(folder)
    assert sorted(before) == [
        "snapshots/osm_gyeongju/boundary.geojson",
        "snapshots/osm_gyeongju/waterways.geojson.gz",
    ]
    assert all(len(value) == 64 for value in before.values())

    write_snapshot(folder, make_data(waterway_count=7))

    after = snapshot_digests(folder)
    assert (
        after["snapshots/osm_gyeongju/boundary.geojson"]
        == before["snapshots/osm_gyeongju/boundary.geojson"]
    )
    assert (
        after["snapshots/osm_gyeongju/waterways.geojson.gz"]
        != before["snapshots/osm_gyeongju/waterways.geojson.gz"]
    )


def test_a_missing_snapshot_says_how_to_get_one(tmp_path: Path) -> None:
    with pytest.raises(SnapshotError, match="--force"):
        read_snapshot(tmp_path / "nowhere")


@pytest.mark.parametrize(
    ("name", "content"),
    [
        (BOUNDARY_NAME, b"{ not json"),
        (WATERWAYS_NAME, b"not gzip"),
        (WATERWAYS_NAME, gzip.compress(b"{}")[:-4]),
        (BOUNDARY_NAME, b"[]"),
    ],
)
def test_damaged_files_are_rejected(folder: Path, name: str, content: bytes) -> None:
    (folder / name).write_bytes(content)

    with pytest.raises(SnapshotError, match="스냅샷"):
        read_snapshot(folder)


def test_a_file_that_expands_too_much_is_rejected(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(osm_snapshot, "MAX_BYTES", 100)

    with pytest.raises(SnapshotError, match="크기"):
        read_snapshot(folder)


@pytest.mark.parametrize(
    ("name", "change"),
    [
        (BOUNDARY_NAME, lambda d: d.pop("snapshot")),
        (BOUNDARY_NAME, lambda d: d["snapshot"].update(osm_base_timestamp="yesterday")),
        (BOUNDARY_NAME, lambda d: d["snapshot"].update(retrieved_at="2026-12-19")),
        (BOUNDARY_NAME, lambda d: d["snapshot"].update(dataset_id="other")),
        (BOUNDARY_NAME, lambda d: d["features"].clear()),
        (BOUNDARY_NAME, lambda d: d["features"][0]["properties"].update(osm_id=1)),
        (BOUNDARY_NAME, lambda d: d["features"][0]["geometry"].update(type="Polygon")),
        (
            BOUNDARY_NAME,
            lambda d: d["features"][0]["geometry"]["coordinates"][0][0].pop(),
        ),
        (WATERWAYS_NAME, lambda d: d["features"][0]["properties"].update(kind="ditch")),
        (WATERWAYS_NAME, lambda d: d["features"][0]["properties"].update(osm_id=True)),
        (WATERWAYS_NAME, lambda d: d["features"][0]["properties"].update(name=3)),
        (WATERWAYS_NAME, lambda d: d["features"].append(d["features"][0])),
        (
            WATERWAYS_NAME,
            lambda d: d["features"][0]["geometry"]["coordinates"].__setitem__(0, [12.0, 3.0]),
        ),
        (
            WATERWAYS_NAME,
            lambda d: d["features"][0]["geometry"].update(coordinates=[[129.1, 35.7]]),
        ),
    ],
)
def test_content_that_does_not_fit_the_format_is_rejected(
    folder: Path, name: str, change: Any
) -> None:
    document = load(folder, name)
    change(document)
    rewrite(folder, name, document)

    with pytest.raises(SnapshotError, match="스냅샷"):
        read_snapshot(folder)


def test_a_failed_write_keeps_the_previous_snapshot(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = {path.name: path.read_bytes() for path in folder.iterdir()}

    def broken(data: bytes) -> bytes:
        raise OSError("시험용 쓰기 실패")

    monkeypatch.setattr(osm_snapshot, "_compress", broken)

    with pytest.raises(OSError, match="시험용"):
        write_snapshot(folder, make_data(waterway_count=9))

    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before

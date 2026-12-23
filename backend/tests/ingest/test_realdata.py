"""`chigis fetch`로 받은 실제 자료(data/raw)가 있을 때만 확인하는 검사. 없으면 건너뛴다."""

import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pytest

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.config import REPO_ROOT

pytestmark = pytest.mark.realdata

RAW = REPO_ROOT / "data" / "raw"
BOUNDARY_DIR = RAW / "khs_designated_boundary"
ATTRIBUTES_DIR = RAW / "khs_heritage_attributes"
RECORD_FIELDS = {
    "name",
    "designation_name",
    "category_major",
    "category_mid",
    "category_minor",
    "category_detail",
    "era",
    "address",
    "designated_on",
    "relocated",
    "source_updated_at",
    "api_lon",
    "api_lat",
}


def load_manifest(folder: Path, output: str) -> Manifest:
    manifest = read_manifest(folder / MANIFEST_FILENAME)
    if manifest is None or not (folder / output).exists():
        pytest.skip("data/raw에 수집 결과가 없습니다. `uv run chigis fetch`를 실행하면 검사합니다.")
    return manifest


@pytest.fixture(scope="module")
def boundary_manifest() -> Manifest:
    return load_manifest(BOUNDARY_DIR, "boundary.gpkg")


@pytest.fixture(scope="module")
def attributes_manifest() -> Manifest:
    return load_manifest(ATTRIBUTES_DIR, "attributes.json")


@pytest.fixture(scope="module")
def boundary(boundary_manifest: Manifest) -> gpd.GeoDataFrame:
    return gpd.read_file(BOUNDARY_DIR / "boundary.gpkg", layer="boundary")


@pytest.fixture
def attributes(attributes_manifest: Manifest) -> dict[str, dict[str, Any]]:
    text = (ATTRIBUTES_DIR / "attributes.json").read_text(encoding="utf-8")
    loaded: dict[str, dict[str, Any]] = json.loads(text)
    return loaded


def test_stored_files_match_their_manifests(
    boundary_manifest: Manifest, attributes_manifest: Manifest
) -> None:
    assert changed_files(boundary_manifest, BOUNDARY_DIR) == []
    assert changed_files(attributes_manifest, ATTRIBUTES_DIR) == []


def test_no_quality_check_failed(
    boundary_manifest: Manifest, attributes_manifest: Manifest
) -> None:
    for manifest in (boundary_manifest, attributes_manifest):
        assert [c.check_id for c in manifest.quality if c.status == "fail"] == []
        assert all(c.message for c in manifest.quality)


def test_boundary_is_epsg5179_valid_multipolygons_with_text_codes(
    boundary: gpd.GeoDataFrame, boundary_manifest: Manifest
) -> None:
    assert boundary.crs is not None
    assert boundary.crs.to_epsg() == 5179
    assert list(boundary.columns) == [
        "heritage_code",
        "designation_code",
        "designation_name",
        "name",
        "area_attr_m2",
        "zone_kind",
        "source_layer",
        "geometry",
    ]
    assert len(boundary) == boundary_manifest.record_count > 0
    assert set(boundary.geom_type) == {"MultiPolygon"}
    assert boundary.geometry.is_valid.all()
    assert not boundary.geometry.is_empty.any()
    assert boundary["heritage_code"].str.fullmatch(r"[0-9]{17}").all()
    assert set(boundary["zone_kind"]) <= {"designated", "protection"}
    counts = boundary["zone_kind"].value_counts().to_dict()
    assert counts == boundary_manifest.counts
    assert not boundary.duplicated(["zone_kind", "heritage_code"]).any()


def test_boundary_lies_inside_gyeongju(boundary: gpd.GeoDataFrame) -> None:
    west, south, east, north = boundary.geometry.to_crs("EPSG:4326").total_bounds

    assert 128.9 <= west <= east <= 129.6
    assert 35.6 <= south <= north <= 36.1


def test_attributes_cover_only_boundary_codes(
    boundary: gpd.GeoDataFrame,
    attributes: dict[str, dict[str, Any]],
    attributes_manifest: Manifest,
) -> None:
    codes = set(boundary["heritage_code"])

    assert set(attributes) <= codes
    assert len(attributes) == attributes_manifest.record_count
    join = next(c for c in attributes_manifest.quality if c.check_id == "attribute_join")
    assert join.value == round(100 * len(set(attributes) & codes) / len(codes), 1)
    assert attributes_manifest.details["boundary_code_count"] == len(codes)


def test_attribute_records_have_the_agreed_shape(attributes: dict[str, dict[str, Any]]) -> None:
    assert attributes
    for code, record in attributes.items():
        assert set(record) == RECORD_FIELDS, code
        assert isinstance(record["relocated"], bool)
        # 중분류·주소·시대는 실제 자료에서 비어 있는 항목이 있다(품질 검사의 경고로 알린다).
        assert record["name"]
        assert record["category_major"]
        if record["designated_on"] is not None:
            date.fromisoformat(record["designated_on"])
        if record["source_updated_at"] is not None:
            datetime.fromisoformat(record["source_updated_at"])
        lon, lat = record["api_lon"], record["api_lat"]
        assert (lon is None) == (lat is None), code
        if lon is not None:
            assert math.isfinite(lon)
            assert math.isfinite(lat)
            assert lon != 0
            assert lat != 0
        assert record["relocated"] == ("국립경주박물관" in (record["address"] or ""))


def test_every_boundary_code_has_a_stored_detail_response(
    boundary: gpd.GeoDataFrame, attributes_manifest: Manifest
) -> None:
    stored = {Path(f.path).stem for f in attributes_manifest.files if f.path.startswith("detail/")}

    assert stored == set(boundary["heritage_code"])
    for entry in attributes_manifest.files:
        assert entry.role == "derived" or entry.origin in {"downloaded", "inherited"}

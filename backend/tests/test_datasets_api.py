import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from chigis.catalog.manifest import MANIFEST_FILENAME
from chigis.config import REPO_ROOT
from chigis.ingest.khs_boundary import fetch_boundary
from tests.data_support import (
    Rig,
    build_world,
    make_manifest_file,
    make_rig,
    make_test_manifest,
)
from tests.i18n.support import untranslated
from tests.support import error_envelope

URL = "/api/v1/datasets"
RECORD_KEYS = [
    "dataset_id",
    "title",
    "source_org",
    "source_url",
    "license",
    "license_status",
    "attribution",
    "valid_time",
    "crs",
    "geometry_type",
    "record_unit",
    "spatial_resolution",
    "data_status",
    "sensitive_level",
    "spatial_extent",
    "processing_crs",
    "processing",
    "position_error",
    "in_analysis",
    "purpose",
    "exclusion_reason",
    "notes",
]
STATUS_KEYS = ["fetched", "retrieved_at", "record_count", "quality", "problem"]


def catalog_entry(dataset_id: str, **changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "dataset_id": dataset_id,
        "title": f"시험용 {dataset_id}",
        "source_org": "시험 기관",
        "source_url": None,
        "license": None,
        "license_status": "unconfirmed",
        "attribution": None,
        "valid_time": None,
        "crs": None,
        "geometry_type": None,
        "record_unit": "건",
        "spatial_resolution": None,
        "data_status": "simulated",
        "sensitive_level": "public",
        "spatial_extent": "시험용 범위",
        "processing_crs": None,
        "processing": "시험용 처리 과정",
        "position_error": None,
        "in_analysis": True,
        "purpose": "시험용 쓰임",
        "exclusion_reason": None,
        "notes": None,
    }
    return base | changes


def write_catalog(data_dir: Path, *entries: dict[str, Any]) -> None:
    path = data_dir / "catalog" / "datasets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"schema_version": 1, "datasets": list(entries)}, ensure_ascii=False),
        encoding="utf-8",
    )


def write_fetched(data_dir: Path, dataset_id: str, *, output: bool = True) -> Path:
    folder = data_dir / "raw" / dataset_id
    folder.mkdir(parents=True)
    result = b"derived"
    manifest = make_test_manifest(
        [
            make_manifest_file("source.zip", b"source"),
            make_manifest_file("result.gpkg", result, role="derived"),
        ],
        dataset_id=dataset_id,
    )
    (folder / "source.zip").write_bytes(b"source")
    if output:
        (folder / "result.gpkg").write_bytes(result)
    (folder / MANIFEST_FILENAME).write_text(manifest.model_dump_json(), encoding="utf-8")
    return folder


def test_not_yet_fetched_datasets_are_listed_and_are_not_an_error(
    client: TestClient, data_dir: Path
) -> None:
    write_catalog(data_dir, catalog_entry("first_set"), catalog_entry("second_set"))

    response = client.get(URL)

    assert response.status_code == 200
    items = response.json()["datasets"]
    assert [item["dataset_id"] for item in items] == ["first_set", "second_set"]
    for item in items:
        assert list(item) == [*RECORD_KEYS, *STATUS_KEYS]
        assert item["fetched"] is False
        assert (item["retrieved_at"], item["record_count"], item["quality"]) == (None, None, None)
        assert item["problem"] is None
        # 단위는 카탈로그의 값이라 받기 전에도 있다.
        assert item["record_unit"] == "건"


def test_fetched_dataset_shows_when_how_many_and_quality(
    client: TestClient, data_dir: Path
) -> None:
    write_catalog(data_dir, catalog_entry("first_set"), catalog_entry("second_set"))
    write_fetched(data_dir, "first_set")

    items = {item["dataset_id"]: item for item in client.get(URL).json()["datasets"]}

    fetched = items["first_set"]
    assert fetched["fetched"] is True
    assert fetched["retrieved_at"] == "2026-12-19T03:00:00Z"
    assert fetched["record_count"] == 2
    assert fetched["problem"] is None
    assert fetched["quality"]["summary"] == {"pass": 1, "warn": 1, "fail": 0}
    assert [check["check_id"] for check in fetched["quality"]["checks"]] == ["not_empty", "crs"]
    assert set(fetched["quality"]["checks"][0]) == {
        "check_id",
        "status",
        "value",
        "expected",
        "message",
        "items",
    }
    assert items["second_set"]["fetched"] is False


def test_a_broken_manifest_is_flagged_on_that_item_only(client: TestClient, data_dir: Path) -> None:
    write_catalog(data_dir, catalog_entry("first_set"), catalog_entry("second_set"))
    write_fetched(data_dir, "first_set")
    (data_dir / "raw" / "first_set" / MANIFEST_FILENAME).write_text("{ 깨진 파일", encoding="utf-8")
    write_fetched(data_dir, "second_set")

    response = client.get(URL)

    assert response.status_code == 200
    items = {item["dataset_id"]: item for item in response.json()["datasets"]}
    assert items["first_set"]["fetched"] is False
    assert "수집 기록(manifest.json)을 쓸 수 없습니다" in items["first_set"]["problem"]
    assert "깨진 파일" not in items["first_set"]["problem"]
    assert items["second_set"]["fetched"] is True


def test_missing_result_file_and_foreign_manifest_are_flagged(
    client: TestClient, data_dir: Path
) -> None:
    write_catalog(data_dir, catalog_entry("first_set"), catalog_entry("second_set"))
    write_fetched(data_dir, "first_set", output=False)
    folder = write_fetched(data_dir, "second_set")
    manifest = make_test_manifest(dataset_id="another_set")
    (folder / MANIFEST_FILENAME).write_text(manifest.model_dump_json(), encoding="utf-8")

    items = {item["dataset_id"]: item for item in client.get(URL).json()["datasets"]}

    assert items["first_set"]["fetched"] is False
    assert "result.gpkg" in items["first_set"]["problem"]
    assert items["second_set"]["fetched"] is False
    assert "dataset_id가 이 항목과 다릅니다" in items["second_set"]["problem"]


def test_catalog_file_missing_is_a_server_error_without_leaking_paths(
    client: TestClient, data_dir: Path
) -> None:
    response = client.get(URL)

    assert response.status_code == 500
    assert response.json() == error_envelope(
        "catalog_unavailable", "데이터 카탈로그를 읽을 수 없습니다."
    )
    assert str(data_dir) not in response.text


@pytest.mark.parametrize(
    "content",
    ['{ "깨진": ', '{"schema_version": 1, "datasets": [{"dataset_id": "x"}]}', '{"datasets": []}'],
)
def test_invalid_catalog_is_a_server_error(
    client: TestClient, data_dir: Path, content: str
) -> None:
    path = data_dir / "catalog" / "datasets.json"
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")

    response = client.get(URL)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "catalog_unavailable"
    assert "깨진" not in response.text


def test_post_is_not_allowed(client: TestClient) -> None:
    response = client.post(URL)

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_openapi_documents_the_catalog_fields(client: TestClient) -> None:
    spec = client.get("/api/openapi.json").json()

    assert URL in spec["paths"]
    schema = spec["components"]["schemas"]["DatasetStatus"]
    assert set(RECORD_KEYS + STATUS_KEYS) <= set(schema["properties"])
    assert set(RECORD_KEYS + STATUS_KEYS) <= set(schema["required"])


def test_the_committed_catalog_is_served_as_is(client: TestClient, data_dir: Path) -> None:
    target = data_dir / "catalog"
    target.mkdir(parents=True)
    shutil.copy(REPO_ROOT / "data" / "catalog" / "datasets.json", target / "datasets.json")

    items = client.get(URL).json()["datasets"]

    assert [item["dataset_id"] for item in items] == [
        "khs_designated_boundary",
        "khs_heritage_attributes",
        "osm_gyeongju",
        "cop_dem_glo30",
        "esa_worldcover_2021",
        "juso_addresses",
        "sbiz_building_points",
        "osm_roads",
        "stanford_topo50k_1936",
        "aef_embeddings_2021",
        "dlr_wsf_evolution",
        "khs_heritage_descriptions",
        "khs_alteration_criteria",
        "literature_papers",
    ]
    assert {item["fetched"] for item in items} == {False}
    assert items[1]["license_status"] == "confirmed"
    units = [item["record_unit"] for item in items]
    assert units == [
        *["건", "건", "건", "화소", "화소", "건", "건", "건", "장", "화소"],
        *["화소", "건", "건", "편"],
    ]


def test_the_committed_catalog_is_served_in_english_without_korean(
    client: TestClient, data_dir: Path
) -> None:
    target = data_dir / "catalog"
    target.mkdir(parents=True)
    shutil.copy(REPO_ROOT / "data" / "catalog" / "datasets.json", target / "datasets.json")

    body = client.get(URL, headers={"Accept-Language": "en"}).json()

    items = {item["dataset_id"]: item for item in body["datasets"]}
    assert len(items) == 14
    assert untranslated(body) == []
    assert items["literature_papers"]["record_unit"] == "papers"
    assert items["khs_heritage_attributes"]["license"].startswith('Marked "no restrictions on use"')
    assert items["cop_dem_glo30"]["valid_time"] == "Observed 12/2010–1/2015"
    assert items["juso_addresses"]["purpose"] == "Finding places by address"
    assert items["juso_addresses"]["processing_crs"] is None
    assert items["stanford_topo50k_1936"]["processing_crs"] == (
        "EPSG:3857 (map display), EPSG:5179 (reading land use)"
    )
    assert items["stanford_topo50k_1936"]["exclusion_reason"].endswith(
        "It is not used as evidence that a site exists, either."
    )
    assert items["khs_designated_boundary"]["exclusion_reason"] is None


def test_a_real_fetch_result_appears_in_the_listing(
    client: TestClient, data_dir: Path, tmp_path: Path
) -> None:
    shutil.copytree(REPO_ROOT / "data" / "catalog", data_dir / "catalog")
    rig: Rig = make_rig(tmp_path, build_world())
    try:
        fetch_boundary(rig.new_run())
    finally:
        rig.close()

    items = {item["dataset_id"]: item for item in client.get(URL).json()["datasets"]}

    boundary = items["khs_designated_boundary"]
    assert (boundary["fetched"], boundary["record_count"]) == (True, 5)
    assert boundary["quality"]["summary"] == {"pass": 9, "warn": 0, "fail": 0}
    assert boundary["crs"] == "EPSG:5179"
    assert items["khs_heritage_attributes"]["fetched"] is False

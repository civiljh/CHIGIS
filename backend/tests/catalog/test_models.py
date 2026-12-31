import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from chigis.catalog.models import CatalogFile, DatasetRecord
from chigis.catalog.store import CatalogError, catalog_path, load_catalog, raw_dir
from chigis.config import REPO_ROOT
from chigis.histmap import texts as history_texts
from chigis.i18n.phrasebook import phrasebook
from chigis.ingest import osm_overpass, osm_snapshot, raster_datasets
from tests.i18n.support import assert_english

FIELDS = [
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
NULLABLE = [
    "source_url",
    "license",
    "attribution",
    "valid_time",
    "crs",
    "geometry_type",
    "spatial_resolution",
    "processing_crs",
    "position_error",
    "exclusion_reason",
    "notes",
]


def record(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "dataset_id": "test_dataset",
        "title": "시험용 데이터셋",
        "source_org": "시험 기관",
        "source_url": "https://example.invalid/data",
        "license": "시험용 이용 조건",
        "license_status": "unconfirmed",
        "attribution": ["출처: 시험 기관"],
        "valid_time": None,
        "crs": "EPSG:5179",
        "geometry_type": "Polygon",
        "record_unit": "건",
        "spatial_resolution": None,
        "data_status": "simulated",
        "sensitive_level": "public",
        "spatial_extent": "시험용 범위",
        "processing_crs": "EPSG:5179",
        "processing": "시험용 처리 과정",
        "position_error": None,
        "in_analysis": True,
        "purpose": "시험용 쓰임",
        "exclusion_reason": None,
        "notes": None,
    }
    return base | changes


def test_a_complete_record_is_valid() -> None:
    parsed = DatasetRecord.model_validate(record())

    assert list(parsed.model_dump()) == FIELDS


@pytest.mark.parametrize("field", FIELDS)
def test_no_key_may_be_omitted(field: str) -> None:
    data = record()
    del data[field]

    with pytest.raises(ValidationError):
        DatasetRecord.model_validate(data)


@pytest.mark.parametrize("field", NULLABLE)
def test_unknown_values_are_written_as_null(field: str) -> None:
    parsed = DatasetRecord.model_validate(record(**{field: None}))

    assert parsed.model_dump()[field] is None


@pytest.mark.parametrize(
    "field",
    [
        "dataset_id",
        "title",
        "source_org",
        "license_status",
        "record_unit",
        "spatial_extent",
        "processing",
        "in_analysis",
        "purpose",
    ],
)
def test_required_fields_reject_null(field: str) -> None:
    with pytest.raises(ValidationError):
        DatasetRecord.model_validate(record(**{field: None}))


@pytest.mark.parametrize(
    "changes",
    [
        {"license_status": "probably"},
        {"license_status": True},
        {"data_status": "fake"},
        {"sensitive_level": "secret"},
        {"dataset_id": "Upper"},
        {"dataset_id": "1abc"},
        {"dataset_id": "has-dash"},
        {"dataset_id": ""},
        {"dataset_id": "a" * 65},
        {"title": ""},
        {"record_unit": ""},
        {"source_url": "ftp://example.invalid/x"},
        {"source_url": "example.invalid/x"},
        {"extra_field": 1},
        {"spatial_extent": ""},
        {"processing": ""},
        {"purpose": ""},
        {"in_analysis": "maybe"},
    ],
)
def test_invalid_values_are_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        DatasetRecord.model_validate(record(**changes))


@pytest.mark.parametrize("status", ["real", "simulated", "experimental", "unknown"])
def test_every_data_status_is_accepted(status: str) -> None:
    assert DatasetRecord.model_validate(record(data_status=status)).data_status == status


def test_an_unused_dataset_needs_a_reason() -> None:
    unused = DatasetRecord.model_validate(record(in_analysis=False, exclusion_reason="시험용 까닭"))
    assert unused.exclusion_reason == "시험용 까닭"

    for reason in (None, "", "  "):
        with pytest.raises(ValidationError, match="까닭을 적어야 합니다"):
            DatasetRecord.model_validate(record(in_analysis=False, exclusion_reason=reason))


@pytest.mark.parametrize("reason", ["시험용 까닭", ""])
def test_a_used_dataset_has_no_reason(reason: str) -> None:
    with pytest.raises(ValidationError, match="null이어야 합니다"):
        DatasetRecord.model_validate(record(in_analysis=True, exclusion_reason=reason))


def test_catalog_file_rejects_duplicate_ids_and_unknown_versions() -> None:
    with pytest.raises(ValidationError, match="중복"):
        CatalogFile.model_validate({"schema_version": 1, "datasets": [record(), record()]})
    with pytest.raises(ValidationError):
        CatalogFile.model_validate({"schema_version": 2, "datasets": []})
    with pytest.raises(ValidationError):
        CatalogFile.model_validate({"datasets": []})


def test_load_catalog_reports_problems_without_echoing_content(tmp_path: Path) -> None:
    path = catalog_path(tmp_path)
    with pytest.raises(CatalogError, match="읽을 수 없습니다"):
        load_catalog(path)
    path.parent.mkdir(parents=True)
    path.write_text("{ 시험용 깨진 JSON", encoding="utf-8")
    with pytest.raises(CatalogError, match="형식이 올바르지 않습니다") as caught:
        load_catalog(path)
    assert "깨진 JSON" not in str(caught.value)
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(CatalogError, match="읽을 수 없습니다"):
        load_catalog(path)
    path.write_text("[" * 100_000, encoding="utf-8")
    with pytest.raises(CatalogError):
        load_catalog(path)


def test_raw_dir_rejects_ids_that_could_escape_the_data_folder(tmp_path: Path) -> None:
    assert raw_dir(tmp_path, "abc") == tmp_path / "raw" / "abc"
    for bad in ["../x", "a/b", "", "A", ".."]:
        with pytest.raises(ValueError, match="dataset_id"):
            raw_dir(tmp_path, bad)


def committed() -> list[DatasetRecord]:
    return load_catalog(REPO_ROOT / "data" / "catalog" / "datasets.json")


KHS = ("khs_designated_boundary", "khs_heritage_attributes")
OPEN_DATA = ("osm_gyeongju", "cop_dem_glo30", "esa_worldcover_2021")
HISTORY = "stanford_topo50k_1936"
EMBEDDING = "aef_embeddings_2021"
ADDRESS = ("juso_addresses", "sbiz_building_points", "osm_roads")
# 뒤 기능(연도별 변화, 문헌 검색, 법령과 규제)만 읽는 자료. 분석에는 쓰지 않는다.
LATER = (
    "dlr_wsf_evolution",
    "khs_heritage_descriptions",
    "khs_alteration_criteria",
    "literature_papers",
)


def test_the_committed_catalog_is_valid_and_lists_the_fourteen_datasets() -> None:
    records = {entry.dataset_id: entry for entry in committed()}

    assert set(records) == {*KHS, *OPEN_DATA, *ADDRESS, HISTORY, EMBEDDING, *LATER}
    raw = json.loads((REPO_ROOT / "data" / "catalog" / "datasets.json").read_text("utf-8"))
    for item in raw["datasets"]:
        assert list(item) == FIELDS


def test_the_committed_catalog_names_the_unit_of_each_count() -> None:
    # 건수가 표고·토지피복에서는 화소 수, 과거 지도에서는 장수다. 단위 없이는 틀리게 읽힌다.
    assert {entry.dataset_id: entry.record_unit for entry in committed()} == {
        "khs_designated_boundary": "건",
        "khs_heritage_attributes": "건",
        "osm_gyeongju": "건",
        "cop_dem_glo30": "화소",
        "esa_worldcover_2021": "화소",
        "juso_addresses": "건",
        "sbiz_building_points": "건",
        "osm_roads": "건",
        "stanford_topo50k_1936": "장",
        "aef_embeddings_2021": "화소",
        "dlr_wsf_evolution": "화소",
        "khs_heritage_descriptions": "건",
        "khs_alteration_criteria": "건",
        "literature_papers": "편",
    }


def test_the_committed_catalog_does_not_claim_an_unverified_license() -> None:
    records = {entry.dataset_id: entry for entry in committed()}

    boundary = records["khs_designated_boundary"]
    attributes = records["khs_heritage_attributes"]
    # 2026-12-31에 공공데이터포털 15034324의 안내가 이 주소를 가리키는 것을 확인했다.
    assert attributes.license_status == "confirmed"
    assert "15034324" in (attributes.license or "")
    assert "이용허락범위 제한 없음" in (attributes.license or "")
    assert "재배포하지 않는다" not in (attributes.notes or "")
    assert boundary.license_status == "confirmed"
    assert "공공누리 유형 표시는 확인하지 못했다" in (boundary.license or "")
    assert boundary.crs == "EPSG:5179"
    assert attributes.crs is None
    for dataset_id in KHS:
        assert records[dataset_id].source_org == "국가유산청"
    for entry in records.values():
        assert entry.data_status == "real"
        assert entry.sensitive_level == "public"
        # 논문은 출처 주소가 하나가 아니라서 literature.json에 논문마다 적는다.
        assert (entry.source_url is None) == (entry.dataset_id == "literature_papers")


def test_the_open_datasets_record_their_licence_and_origin_crs() -> None:
    records = {entry.dataset_id: entry for entry in committed()}

    for dataset_id in OPEN_DATA:
        assert records[dataset_id].license_status == "confirmed"
        assert records[dataset_id].crs == "EPSG:4326"
    assert "ODbL" in (records["osm_gyeongju"].license or "")
    assert "CC BY 4.0" in (records["esa_worldcover_2021"].license or "")
    assert records["esa_worldcover_2021"].valid_time == "2021"
    notes = records["osm_gyeongju"].notes or ""
    assert "manifest" in notes
    assert "data/snapshots/osm_gyeongju/README.md" in notes


# 영어 응답에서 옮기는 칸(`chigis.i18n.rules`의 datasets 규칙)
TRANSLATED = (
    "title",
    "source_org",
    "license",
    "attribution",
    "record_unit",
    "notes",
    "spatial_resolution",
    "valid_time",
    "crs",
    "spatial_extent",
    "processing_crs",
    "processing",
    "position_error",
    "purpose",
    "exclusion_reason",
)


@pytest.mark.parametrize("field", TRANSLATED)
def test_every_committed_value_has_english(field: str) -> None:
    for entry in committed():
        value = entry.model_dump()[field]
        for text in value if isinstance(value, list) else [value]:
            if text is not None:
                assert_english(text, phrasebook().translate(text))


def test_the_attribution_texts_are_the_ones_in_the_data_catalog_document() -> None:
    records = {entry.dataset_id: entry for entry in committed()}
    document = (REPO_ROOT / "docs" / "DATA_CATALOG.md").read_text(encoding="utf-8")
    dem_section = document[document.index("### 1.4 ") : document.index("### 1.5 ")]
    notices = [line[2:] for line in dem_section.splitlines() if line.startswith("> ")]

    assert len(notices) == 2
    assert records["cop_dem_glo30"].attribution == notices
    for dataset_id in OPEN_DATA:
        attribution = records[dataset_id].attribution
        assert attribution
        assert all(text in document for text in attribution)


def test_the_history_map_is_a_public_domain_picture_that_is_not_analysed() -> None:
    record = {entry.dataset_id: entry for entry in committed()}[HISTORY]

    assert record.license_status == "confirmed"
    assert "Public Domain Mark 1.0" in (record.license or "")
    assert record.attribution == list(history_texts.ATTRIBUTION)
    assert record.crs == "EPSG:4301(도엽 여백에 인쇄된 경위도)"
    assert record.data_status == "real"
    assert "계산에는 쓰지 않는다" in (record.notes or "")


def test_the_collectors_record_the_same_attribution_as_the_catalog() -> None:
    records = {entry.dataset_id: entry for entry in committed()}

    assert records["osm_gyeongju"].attribution == [osm_snapshot.ATTRIBUTION]
    assert records["osm_gyeongju"].source_url == osm_overpass.OVERPASS_ENDPOINT
    dem, landcover = raster_datasets._dem_product(), raster_datasets._landcover_product()
    assert records["cop_dem_glo30"].attribution == list(dem.attribution)
    assert records["esa_worldcover_2021"].attribution == list(landcover.attribution)

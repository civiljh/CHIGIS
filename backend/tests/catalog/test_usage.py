"""자료 목록의 "분석에 씀"이 실제 파이프라인의 입력과 같은지 확인한다."""

import json
import os
from pathlib import Path
from typing import Final

import pytest

from chigis.catalog.models import DatasetRecord
from chigis.catalog.store import catalog_path, load_catalog
from chigis.config import REPO_ROOT
from chigis.geo.crs import ANALYSIS_CRS
from chigis.risk.inputs import SOURCE_IDS

# 목록은 저장소의 것을 보고, 만든 결과는 CHIGIS_DATA_DIR의 것을 본다.
CATALOG: Final = catalog_path(REPO_ROOT / "data")
BUILD_DIR: Final = Path(os.environ.get("CHIGIS_DATA_DIR") or REPO_ROOT / "data") / "build"


def used_in_analysis() -> list[DatasetRecord]:
    return [record for record in load_catalog(CATALOG) if record.in_analysis]


def test_the_datasets_marked_as_used_are_the_ones_the_pipeline_reads() -> None:
    assert {record.dataset_id for record in used_in_analysis()} == set(SOURCE_IDS)


def test_used_datasets_are_processed_in_the_analysis_crs() -> None:
    for record in used_in_analysis():
        if record.processing_crs is not None:
            assert record.processing_crs == ANALYSIS_CRS, record.dataset_id


@pytest.mark.realdata
def test_the_datasets_marked_as_used_are_the_inputs_of_the_built_result() -> None:
    manifest = BUILD_DIR / "manifest.json"
    if not manifest.is_file():
        pytest.skip(f"실제 자료의 분석 결과가 없습니다: {BUILD_DIR}")
    inputs = json.loads(manifest.read_text(encoding="utf-8"))["inputs"]

    assert set(inputs) == {record.dataset_id for record in used_in_analysis()}

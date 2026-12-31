from collections.abc import Iterator
from pathlib import Path

import pytest

from chigis.ingest import runner
from chigis.ingest.context import DatasetOutcome, FetchContext
from chigis.ingest.errors import (
    FetchError,
    PrerequisiteError,
    QualityFailedError,
    SourceRefusedError,
)
from chigis.ingest.registry import REGISTRY, IngestSpec
from chigis.ingest.runner import UnknownDatasetError, run_fetch, select_specs
from tests.data_support import Rig, build_empty_region_zip, build_world, make_rig

BOUNDARY = "khs_designated_boundary"
ATTRIBUTES = "khs_heritage_attributes"
OSM = "osm_gyeongju"
DEM = "cop_dem_glo30"
LANDCOVER = "esa_worldcover_2021"
JUSO = "juso_addresses"
BUILDING_POINTS = "sbiz_building_points"
ROAD_LINES = "osm_roads"
HISTORY = "stanford_topo50k_1936"
EMBEDDING = "aef_embeddings_2021"
LATER = [
    "dlr_wsf_evolution",
    "khs_heritage_descriptions",
    "khs_alteration_criteria",
    "literature_papers",
]
# 뒤 데이터셋이 앞 결과를 쓴다: 속성은 경계의 유산 코드를, OSM의 겹침 검사는 국가유산 경계를,
# 래스터는 OSM 경계의 범위를, 주소 찾기 자료는 OSM 경계와 주소 목록을 쓴다.
ALL = [BOUNDARY, ATTRIBUTES, OSM, DEM, LANDCOVER, JUSO, BUILDING_POINTS, ROAD_LINES]


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Rig]:
    # 실행 시험은 국가유산청 두 데이터셋으로 한다. 여덟 데이터셋은 test_fetch_all.py에서 한다.
    khs_only = tuple(spec for spec in REGISTRY if spec.dataset_id in (BOUNDARY, ATTRIBUTES))
    monkeypatch.setattr(runner, "REGISTRY", khs_only)
    made = make_rig(tmp_path, build_world())
    yield made
    made.close()


def test_registry_lists_every_dataset_after_what_it_depends_on() -> None:
    assert [spec.dataset_id for spec in REGISTRY] == [*ALL, HISTORY, EMBEDDING, *LATER]
    optional = [spec.dataset_id for spec in REGISTRY if spec.optional]
    assert optional == [HISTORY, EMBEDDING, *LATER]


def test_select_specs_keeps_registry_order_and_drops_duplicates() -> None:
    chosen = select_specs([ATTRIBUTES, BOUNDARY, ATTRIBUTES])

    assert [spec.dataset_id for spec in chosen] == [BOUNDARY, ATTRIBUTES]
    assert [spec.dataset_id for spec in select_specs(None)] == ALL
    assert [spec.dataset_id for spec in select_specs([])] == ALL
    assert [spec.dataset_id for spec in select_specs([BOUNDARY])] == [BOUNDARY]
    assert [spec.dataset_id for spec in select_specs([LANDCOVER, OSM, DEM])] == [
        OSM,
        DEM,
        LANDCOVER,
    ]
    # 선택 항목은 이름을 지정할 때만 고른다.
    assert [spec.dataset_id for spec in select_specs([HISTORY, DEM])] == [DEM, HISTORY]


def test_select_specs_rejects_unknown_ids_and_names_the_valid_ones() -> None:
    with pytest.raises(UnknownDatasetError) as caught:
        select_specs([BOUNDARY, "nope", "other"])

    message = str(caught.value)
    assert "nope, other" in message
    assert BOUNDARY in message
    assert ATTRIBUTES in message


def test_full_run_fetches_everything_then_a_second_run_does_nothing(rig: Rig) -> None:
    first = run_fetch(rig.new_run())

    assert first.error is None
    assert [outcome.state for outcome in first.outcomes] == ["fetched", "fetched"]
    assert [outcome.record_count for outcome in first.outcomes] == [5, 3]
    assert (first.requests, first.saved_files) == (5, 5)

    second = run_fetch(rig.new_run())

    assert second.error is None
    assert [outcome.state for outcome in second.outcomes] == ["skipped", "skipped"]
    assert (second.requests, second.saved_files) == (0, 0)
    assert len(rig.server.seen) == 5


def test_only_limits_the_run(rig: Rig) -> None:
    report = run_fetch(rig.new_run(), [BOUNDARY])

    assert [outcome.dataset_id for outcome in report.outcomes] == [BOUNDARY]
    assert [seen.kind for seen in rig.server.seen] == ["boundary"]


def test_attributes_alone_need_the_boundary(rig: Rig) -> None:
    report = run_fetch(rig.new_run(), [ATTRIBUTES])

    assert isinstance(report.error, PrerequisiteError)
    assert report.failed_dataset == ATTRIBUTES
    assert report.outcomes == []
    assert rig.server.seen == []


def test_run_stops_at_the_first_failure_and_reports_what_was_not_tried(rig: Rig) -> None:
    rig.server.boundary_zip = build_empty_region_zip()

    report = run_fetch(rig.new_run())

    assert isinstance(report.error, QualityFailedError)
    assert report.failed_dataset == BOUNDARY
    assert report.not_run == [ATTRIBUTES]
    assert [seen.kind for seen in rig.server.seen] == ["boundary"]


def test_refusal_report_carries_the_number_of_saved_files(rig: Rig) -> None:
    rig.server.refuse_from = 4  # 경계 ZIP, 목록, 첫 상세까지 받고 두 번째 상세에서 거부

    report = run_fetch(rig.new_run())

    assert isinstance(report.error, SourceRefusedError)
    assert report.error.saved_count == 3
    assert (report.saved_files, report.requests) == (3, 4)
    assert report.failed_dataset == ATTRIBUTES
    assert [outcome.dataset_id for outcome in report.outcomes] == [BOUNDARY]
    assert len(rig.server.seen) == 4


def test_file_system_errors_are_reported_not_raised(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(context: FetchContext) -> DatasetOutcome:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(runner, "REGISTRY", (IngestSpec(BOUNDARY, broken),))

    report = run_fetch(rig.new_run())

    assert isinstance(report.error, FetchError)
    assert "저장하거나 읽을 수 없습니다" in str(report.error)
    assert report.failed_dataset == BOUNDARY


def test_unexpected_programming_errors_are_not_hidden(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    def buggy(context: FetchContext) -> DatasetOutcome:
        raise KeyError("버그")

    monkeypatch.setattr(runner, "REGISTRY", (IngestSpec(BOUNDARY, buggy),))

    with pytest.raises(KeyError):
        run_fetch(rig.new_run())

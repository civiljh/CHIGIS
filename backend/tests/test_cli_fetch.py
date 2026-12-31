from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from chigis import cli
from chigis.cli import main
from chigis.ingest import runner
from chigis.ingest.context import DatasetOutcome
from chigis.ingest.http import PoliteClient
from chigis.ingest.registry import REGISTRY
from tests.data_support import (
    Rig,
    build_boundary_zip,
    build_empty_region_zip,
    build_world,
    default_sites,
    make_client,
    make_rig,
)

REFUSAL_LINE = (
    "국가유산청 서버가 요청을 거부해 멈췄습니다. 받은 {count}건은 저장했습니다. "
    "30분 이상 지난 뒤 같은 명령을 다시 실행하면 이어서 받습니다."
)


class Factory:
    def __init__(self, rig: Rig) -> None:
        self.rig = rig
        self.made: list[PoliteClient] = []

    def __call__(self) -> PoliteClient:
        client = make_client(self.rig.server, self.rig.clock)
        self.made.append(client)
        return client


@pytest.fixture
def factory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Factory]:
    rig = make_rig(tmp_path, build_world())
    made = Factory(rig)
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(rig.data_dir))
    monkeypatch.setattr(cli, "CLIENT_FACTORY", made)
    # 여기서는 국가유산청 수집의 화면 출력을 시험한다. OSM·래스터는 스냅샷과 타일이 필요해
    # tests/ingest/test_fetch_all.py에서 다섯 데이터셋을 함께 시험한다.
    khs_only = tuple(spec for spec in REGISTRY if spec.dataset_id.startswith("khs_"))
    monkeypatch.setattr(runner, "REGISTRY", khs_only)
    yield made
    rig.close()


def test_fetch_downloads_everything_and_summarizes_in_korean(
    factory: Factory, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["fetch"]) == 0

    out = capsys.readouterr()
    assert "수집 결과:" in out.out
    assert (
        "- khs_designated_boundary: 서버에서 받음, 5건 (품질 검사: 통과 9 · 경고 0 · 실패 0)"
        in out.out
    )
    assert (
        "- khs_heritage_attributes: 서버에서 받음, 3건 (품질 검사: 통과 6 · 경고 0 · 실패 0)"
        in out.out
    )
    assert "요청 5건, 새로 저장한 파일 5건." in out.out
    assert "지정구역·보호구역 경계 ZIP을 요청합니다" in out.out
    assert out.err == ""
    assert len(factory.rig.server.seen) == 5


def test_summary_counts_rasters_in_pixels_and_heritage_in_items(
    factory: Factory, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    units = {
        "khs_designated_boundary": "건",
        "cop_dem_glo30": "화소",
        "esa_worldcover_2021": "화소",
        "aef_embeddings_2021": "화소",
        "dlr_wsf_evolution": "화소",
        "literature_papers": "편",
    }
    outcomes = [DatasetOutcome(dataset_id, "fetched", 7, {}) for dataset_id in units]
    monkeypatch.setattr(cli, "run_fetch", lambda context, only: runner.RunReport(outcomes))

    assert main(["fetch"]) == 0

    out = capsys.readouterr().out
    for dataset_id, unit in units.items():
        assert f"- {dataset_id}: 서버에서 받음, 7{unit} (" in out


def test_second_fetch_sends_nothing(factory: Factory, capsys: pytest.CaptureFixture[str]) -> None:
    main(["fetch"])
    capsys.readouterr()

    assert main(["fetch"]) == 0

    out = capsys.readouterr().out
    assert out.count("이미 받아 둠(요청 없음)") == 2
    assert "요청 0건, 새로 저장한 파일 0건." in out
    assert len(factory.rig.server.seen) == 5


def test_only_selects_datasets(factory: Factory, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["fetch", "--only", "khs_designated_boundary"]) == 0

    out = capsys.readouterr().out
    assert "khs_designated_boundary" in out
    assert "khs_heritage_attributes" not in out
    assert len(factory.rig.server.seen) == 1


def test_force_requests_the_zip_and_list_again(
    factory: Factory, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["fetch"])

    assert main(["fetch", "--force"]) == 0

    assert len(factory.rig.server.seen) == 7
    assert "요청 2건" in capsys.readouterr().out


def test_unknown_dataset_is_a_usage_error_and_creates_no_client(
    factory: Factory, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["fetch", "--only", "no_such_dataset"]) == 2

    err = capsys.readouterr().err
    assert "수집 방법이 없는 데이터셋입니다: no_such_dataset" in err
    assert factory.made == []


def test_refusal_exits_with_2_and_the_agreed_message_then_resumes(
    factory: Factory, capsys: pytest.CaptureFixture[str]
) -> None:
    factory.rig.server.refuse_from = 4

    assert main(["fetch"]) == 2

    captured = capsys.readouterr()
    assert captured.err.splitlines()[0] == REFUSAL_LINE.format(count=3)
    assert "HTTP 429" in captured.err
    assert len(factory.rig.server.seen) == 4
    assert "Traceback" not in captured.err
    before = len(factory.rig.server.seen)
    factory.rig.server.refuse_from = None

    assert main(["fetch"]) == 0

    assert [seen.kind for seen in factory.rig.server.seen[before:]] == ["detail", "detail"]
    assert "요청 2건" in capsys.readouterr().out


@pytest.mark.parametrize("style", ["connect", "read", "remote_protocol", "403"])
def test_connection_level_refusals_also_exit_with_2(
    factory: Factory, capsys: pytest.CaptureFixture[str], style: str
) -> None:
    factory.rig.server.refuse_from = 1
    factory.rig.server.refusal_style = style  # type: ignore[assignment]

    assert main(["fetch"]) == 2

    assert capsys.readouterr().err.splitlines()[0] == REFUSAL_LINE.format(count=0)
    assert len(factory.rig.server.seen) == 1


def test_quality_failure_exits_with_1_and_says_nothing_was_saved(
    factory: Factory, capsys: pytest.CaptureFixture[str]
) -> None:
    factory.rig.server.boundary_zip = build_empty_region_zip()

    assert main(["fetch"]) == 1

    err = capsys.readouterr().err
    assert "오류: khs_designated_boundary 수집에 실패했습니다." in err
    assert "[fail] not_empty" in err
    assert "새 결과는 저장하지 않았습니다" in err
    assert "시도하지 못한 데이터셋: khs_heritage_attributes" in err
    assert "Traceback" not in err
    assert [seen.kind for seen in factory.rig.server.seen] == ["boundary"]


def test_warnings_are_printed_under_the_dataset(
    factory: Factory, capsys: pytest.CaptureFixture[str]
) -> None:
    sites = default_sites()
    mismatched = [replace(site, area_attr=1) if i == 0 else site for i, site in enumerate(sites)]
    factory.rig.server.boundary_zip = build_boundary_zip(mismatched)

    assert main(["fetch", "--only", "khs_designated_boundary"]) == 0

    out = capsys.readouterr().out
    assert "경고 1" in out
    assert "[warn] area_consistency:" in out


def test_invalid_settings_stop_before_any_request(
    factory: Factory, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_PORT", "0")

    assert main(["fetch"]) == 2

    assert "CHIGIS_PORT" in capsys.readouterr().err
    assert factory.made == []


def test_help_describes_the_command_in_korean(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["fetch", "--help"])

    assert caught.value.code == 0
    out = capsys.readouterr().out
    assert "--only" in out
    assert "--force" in out
    assert "1.5초" in out
    assert "이어서 받습니다" in out


def test_top_level_help_lists_fetch(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])

    assert "fetch" in capsys.readouterr().out

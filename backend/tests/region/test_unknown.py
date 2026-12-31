"""`CHIGIS_REGION`이 모르는 이름이면 요청하거나 파일을 만들기 전에 알리고 멈춘다.

서버는 요청을 받기 전, 앱을 만들 때 멈춘다.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chigis import __version__
from chigis.api.app import create_app
from chigis.config import Settings
from chigis.geo import build
from chigis.ingest.errors import IngestError
from chigis.ingest.refresh import check_updates
from chigis.ingest.runner import run_fetch
from chigis.region import RegionError, active
from tests.data_support import Rig, build_world, make_rig


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Rig]:
    made = make_rig(tmp_path, build_world())
    monkeypatch.setattr(active, "_loaded", None)
    monkeypatch.setenv("CHIGIS_REGION", "nowhere")
    yield made
    made.close()


def test_fetch_reports_the_unknown_name_without_requests(rig: Rig) -> None:
    report = run_fetch(rig.new_run(), only=["khs_designated_boundary"])

    assert isinstance(report.error, IngestError)
    assert "모르는 도시 이름입니다: 'nowhere'" in str(report.error)
    assert report.failed_dataset == "khs_designated_boundary"
    assert rig.server.seen == []


def test_check_updates_stops_before_making_a_folder(rig: Rig) -> None:
    client = rig.new_run().client

    with pytest.raises(IngestError, match="모르는 도시 이름"):
        check_updates(rig.data_dir, client, rig.reporter, __version__)

    assert rig.server.seen == []
    assert not (rig.data_dir / "updates").exists()


@pytest.mark.usefixtures("rig")
def test_the_build_command_fails_with_a_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert build.main(["--data-dir", str(tmp_path / "data")]) == 1

    assert "모르는 도시 이름" in capsys.readouterr().err


def test_the_server_does_not_start_with_an_unknown_name(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(active, "_loaded", None)
    monkeypatch.setenv("CHIGIS_REGION", "nowhere")

    with pytest.raises(RegionError, match="모르는 도시 이름입니다: 'nowhere'"):
        create_app(settings)


def test_the_server_starts_with_the_default_name(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(active, "_loaded", None)
    monkeypatch.delenv("CHIGIS_REGION", raising=False)

    response = TestClient(create_app(settings)).get("/api/v1/health")

    assert response.status_code == 200

"""`CHIGIS_PRELOAD`: 요청을 받기 전에 분석 결과와 주소 색인을 읽는다."""

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chigis.address.build import build_address
from chigis.address.result import AddressStore
from chigis.config import Settings
from chigis.store import loader
from tests.address import support as address_support
from tests.store import support
from tests.support import make_app


@pytest.fixture(scope="module")
def data_with_everything(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("preload") / "data"
    address_support.build_world(data_dir)
    build_address(data_dir)
    support.build_world(data_dir)
    return data_dir


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """읽은 것을 차례대로 적는다."""
    seen: list[str] = []
    load_snapshot, load_index = loader.load_snapshot, AddressStore._load

    def snapshot(build_dir: Path, manifest: bytes) -> object:
        seen.append("analysis")
        return load_snapshot(build_dir, manifest)

    def index(self: AddressStore, document: object) -> object:
        seen.append("address")
        return load_index(self, document)  # type: ignore[arg-type]

    monkeypatch.setattr(loader, "load_snapshot", snapshot)
    monkeypatch.setattr(AddressStore, "_load", index)
    return seen


def client_of(data_dir: Path, preload: bool) -> TestClient:
    settings = Settings(
        _env_file=None, data_dir=data_dir, frontend_dir=data_dir / "no-ui", preload=preload
    )
    return TestClient(make_app(settings), raise_server_exceptions=False)


def test_without_preload_nothing_is_read_at_start(
    data_with_everything: Path, reads: list[str]
) -> None:
    with client_of(data_with_everything, preload=False) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert reads == []


def test_preload_reads_both_before_the_first_request_and_only_once(
    data_with_everything: Path, reads: list[str]
) -> None:
    with client_of(data_with_everything, preload=True) as client:
        assert reads == ["analysis", "address"]

        assert client.get("/api/v1/meta").status_code == 200
        assert client.get("/api/v1/addresses/search", params={"q": "시험로 2"}).status_code == 200
        assert reads == ["analysis", "address"]


def test_the_environment_variable_turns_preload_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHIGIS_PRELOAD", "true")

    assert Settings(_env_file=None).preload is True


def test_missing_data_is_only_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING), client_of(tmp_path, preload=True) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/meta").status_code == 503

    assert "분석 결과를 미리 읽지 못했습니다" in caplog.text
    assert "주소 자료가 없어" in caplog.text


def test_broken_data_is_only_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    for folder, name in (("build", "manifest.json"), ("address", "address.json")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).write_text("깨진 파일", encoding="utf-8")

    with caplog.at_level(logging.WARNING), client_of(tmp_path, preload=True) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/meta").status_code == 503

    assert "분석 결과를 미리 읽지 못했습니다" in caplog.text
    assert "주소 자료를 미리 읽지 못했습니다" in caplog.text


def test_an_unexpected_error_does_not_stop_the_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(self: AddressStore) -> None:
        raise MemoryError

    monkeypatch.setattr(AddressStore, "index", explode)

    with caplog.at_level(logging.ERROR), client_of(tmp_path, preload=True) as client:
        assert client.get("/api/v1/health").status_code == 200

    assert "주소 자료를 미리 읽다가 오류가 났습니다" in caplog.text

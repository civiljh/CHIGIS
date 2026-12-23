import os
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chigis.config import Settings
from tests.support import build_frontend, make_app, make_client


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """개발자의 CHIGIS_* 환경변수가 결과를 바꾸지 않게 한다."""
    for name in [key for key in os.environ if key.startswith("CHIGIS_")]:
        monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def _block_real_network(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """실제 서버로 나가는 요청을 막는다. `network` 표시가 붙은 검사만 예외다.

    가짜 전송 계층(`httpx.MockTransport`)과 FastAPI의 TestClient는 영향을 받지 않는다.
    """
    if request.node.get_closest_marker("network") is not None:
        return

    def refuse(self: httpx.HTTPTransport, outgoing: httpx.Request) -> httpx.Response:
        raise AssertionError(f"시험에서 실제 네트워크 요청이 시도되었습니다: {outgoing.url.host}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    # 일부러 만들지 않는다. 폴더가 없는 경우를 기본 상태로 두고, 필요한 테스트가 만든다.
    return tmp_path / "data"


@pytest.fixture
def frontend_dir(tmp_path: Path) -> Path:
    return tmp_path / "frontend-out"


@pytest.fixture
def settings(data_dir: Path, frontend_dir: Path) -> Settings:
    # _env_file=None: 저장소 루트에 실제 .env가 있어도 테스트가 영향을 받지 않는다.
    return Settings(_env_file=None, data_dir=data_dir, frontend_dir=frontend_dir)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    """화면 파일이 없는 상태의 앱."""
    return make_app(settings)


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    # 500 응답도 본문을 확인해야 하므로 서버 예외를 테스트로 다시 던지지 않는다.
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client_with_frontend(settings: Settings, frontend_dir: Path) -> TestClient:
    """화면 파일이 있는 상태의 앱. 화면 여부는 앱을 만들 때 정해지므로 먼저 파일을 만든다."""
    build_frontend(frontend_dir)
    return make_client(settings)

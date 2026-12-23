"""시험용 분석 결과 한 벌과 그 결과를 읽는 클라이언트. 만든 파일을 바꾸는 시험은 따로 만든다."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api.support import client_for
from tests.store import support


@pytest.fixture(scope="module")
def built_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("data")
    support.build_world(data_dir)
    return data_dir


@pytest.fixture(scope="module")
def built(built_dir: Path) -> TestClient:
    return client_for(built_dir)


@pytest.fixture
def empty_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"

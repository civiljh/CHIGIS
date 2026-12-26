"""그래프 시험은 개발자의 `.env`와 환경변수를 읽지 않는다."""

import pytest

from chigis.graph.__main__ import GraphSettings


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(GraphSettings.model_config, "env_file", None)
    for name in ("CHIGIS_DATA_DIR", "CHIGIS_DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)

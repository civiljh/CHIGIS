import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from chigis.config import Settings
from tests.support import make_app

# 시험용 가짜 비밀 값. 어떤 출력에도 나오면 안 된다.
PLANTED = "PLANTED-DATABASE-PASSWORD"
DATABASE_URL = f"postgresql://someone:{PLANTED}@db.invalid/chigis"
REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_VARIABLES = (
    "CHIGIS_DATA_DIR",
    "CHIGIS_FRONTEND_DIR",
    "CHIGIS_HOST",
    "CHIGIS_PORT",
    "CHIGIS_MAX_BODY_KB",
    "CHIGIS_MAX_CALCULATIONS",
    "CHIGIS_PRELOAD",
    "CHIGIS_WORKFLOW_DB",
    "CHIGIS_DATABASE_URL",
    "CHIGIS_LITERATURE_PGVECTOR",
)


def test_defaults_point_to_repository_root() -> None:
    settings = Settings(_env_file=None)

    assert (REPO_ROOT / "backend" / "pyproject.toml").is_file()
    assert settings.data_dir == REPO_ROOT / "data"
    assert settings.frontend_dir == REPO_ROOT / "frontend" / "out"
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000


def test_default_env_file_is_dotenv_in_repository_root() -> None:
    assert Settings.model_config.get("env_file") == REPO_ROOT / ".env"


def test_environment_variables_override_defaults(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHIGIS_FRONTEND_DIR", str(tmp_path / "front"))
    monkeypatch.setenv("CHIGIS_HOST", "192.168.0.10")
    monkeypatch.setenv("CHIGIS_PORT", "9001")

    settings = Settings(_env_file=None)

    assert settings.data_dir == tmp_path / "data"
    assert settings.frontend_dir == tmp_path / "front"
    assert settings.host == "192.168.0.10"
    assert settings.port == 9001


@pytest.mark.parametrize("name", ENV_VARIABLES)
def test_empty_environment_variable_is_ignored(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    baseline = Settings(_env_file=None)
    monkeypatch.setenv(name, "")

    assert Settings(_env_file=None) == baseline


def test_copying_env_example_to_dotenv_keeps_defaults(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    shutil.copyfile(REPO_ROOT / ".env.example", dotenv)

    assert Settings(_env_file=dotenv) == Settings(_env_file=None)


def test_dotenv_values_are_used_but_environment_wins(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("CHIGIS_PORT=9100\nCHIGIS_HOST=192.168.0.11\n", encoding="utf-8")

    from_file = Settings(_env_file=dotenv)
    assert from_file.port == 9100
    assert from_file.host == "192.168.0.11"

    monkeypatch.setenv("CHIGIS_PORT", "9200")
    assert Settings(_env_file=dotenv).port == 9200


def test_unrelated_dotenv_keys_do_not_break_settings(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "NEXT_PUBLIC_BASEMAP_STYLE_URL=https://style.example/style.json\nCHIGIS_UNKNOWN=1\n",
        encoding="utf-8",
    )

    assert Settings(_env_file=dotenv) == Settings(_env_file=None)


@pytest.mark.parametrize("value", ["0", "-1", "65536", "99999", "abc", "80.5"])
def test_invalid_port_is_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("CHIGIS_PORT", value)

    with pytest.raises(ValidationError, match="port"):
        Settings(_env_file=None)


@pytest.mark.parametrize("port", [1, 8000, 65535])
def test_valid_port_boundaries_are_accepted(port: int) -> None:
    assert Settings(_env_file=None, port=port).port == port


def test_importing_app_module_neither_reads_settings_nor_creates_app() -> None:
    # 잘못된 CHIGIS_PORT가 있어도 import가 성공해야 한다. Settings()가 import 시점에
    # 만들어지면 여기서 ValidationError가 난다.
    code = (
        "import chigis.api.app as module\n"
        "assert not hasattr(module, 'app')\n"
        "assert not hasattr(module, 'settings')\n"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        env={**os.environ, "CHIGIS_PORT": "not-a-number"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_the_optional_features_are_off_by_default() -> None:
    settings = Settings(_env_file=None)

    assert settings.workflow_db is None
    assert settings.database_url is None
    assert settings.literature_pgvector is False


def test_the_optional_features_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CHIGIS_WORKFLOW_DB", str(tmp_path / "workflow.sqlite3"))
    monkeypatch.setenv("CHIGIS_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("CHIGIS_LITERATURE_PGVECTOR", "true")

    settings = Settings(_env_file=None)

    assert settings.workflow_db == tmp_path / "workflow.sqlite3"
    assert settings.database_url is not None
    assert settings.database_url.get_secret_value() == DATABASE_URL
    assert settings.literature_pgvector is True


def test_a_relative_path_is_kept_as_written_like_data_dir(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", "somewhere/data")
    monkeypatch.setenv("CHIGIS_WORKFLOW_DB", "somewhere/workflow.sqlite3")

    settings = Settings(_env_file=None)

    assert settings.data_dir == Path("somewhere/data")
    assert settings.workflow_db == Path("somewhere/workflow.sqlite3")


def test_a_pgvector_flag_that_is_not_a_boolean_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHIGIS_LITERATURE_PGVECTOR", "maybe")

    with pytest.raises(ValidationError, match="literature_pgvector"):
        Settings(_env_file=None)


def test_the_database_address_stays_out_of_texts_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHIGIS_DATABASE_URL", DATABASE_URL)
    settings = Settings(_env_file=None)

    shown = (
        repr(settings),
        str(settings),
        repr(settings.database_url),
        str(settings.database_url),
        str(settings.model_dump()),
        settings.model_dump_json(),
    )
    monkeypatch.setenv("CHIGIS_PORT", "not-a-number")
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)

    assert not [text for text in (*shown, str(caught.value)) if PLANTED in text]


def test_the_database_address_is_neither_logged_nor_answered(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    data_dir = tmp_path / "data"
    (data_dir / "literature").mkdir(parents=True)
    (data_dir / "literature" / "literature.json").write_text("{", encoding="utf-8")
    monkeypatch.setenv("CHIGIS_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("CHIGIS_LITERATURE_PGVECTOR", "true")
    settings = Settings(_env_file=None, data_dir=data_dir, frontend_dir=data_dir / "no-frontend")

    with caplog.at_level(logging.DEBUG):
        client = TestClient(make_app(settings), raise_server_exceptions=False)
        responses = [client.get("/api/v1/features"), client.get("/api/v1/literature")]

    assert [response.status_code for response in responses] == [200, 503]
    assert PLANTED not in caplog.text + "".join(response.text for response in responses)


def test_env_example_names_every_setting() -> None:
    text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")

    assert [n for n in Settings.model_fields if f"\nCHIGIS_{n.upper()}=\n" not in text] == []
    # 법령 확인 명령만 읽는 값은 설정에 넣지 않고 이름만 적는다.
    assert "law_oc" not in Settings.model_fields
    assert "\nCHIGIS_LAW_OC=\n" in text

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from chigis.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_VARIABLES = (
    "CHIGIS_DATA_DIR",
    "CHIGIS_FRONTEND_DIR",
    "CHIGIS_HOST",
    "CHIGIS_PORT",
    "CHIGIS_MAX_BODY_KB",
    "CHIGIS_MAX_CALCULATIONS",
    "CHIGIS_PRELOAD",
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

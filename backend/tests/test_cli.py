import importlib
import importlib.metadata
from pathlib import Path

import pytest
import uvicorn

import chigis
from chigis.api.app import create_app
from chigis.cli import main


class RunRecorder:
    """uvicorn.run을 대신해 호출 인자만 기록한다. 실제로 서버를 띄우지 않는다."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def __call__(self, *args: object, **kwargs: object) -> None:
        self.calls.append((args, kwargs))

    @property
    def kwargs(self) -> dict[str, object]:
        assert len(self.calls) == 1
        return self.calls[0][1]


@pytest.fixture
def uvicorn_run(monkeypatch: pytest.MonkeyPatch) -> RunRecorder:
    recorder = RunRecorder()
    monkeypatch.setattr(uvicorn, "run", recorder)
    return recorder


def test_serve_uses_settings_defaults(uvicorn_run: RunRecorder) -> None:
    assert main(["serve"]) == 0

    assert uvicorn_run.calls[0][0] == ("chigis.api.app:create_app",)
    assert uvicorn_run.kwargs == {
        "factory": True,
        "host": "127.0.0.1",
        "port": 8000,
        "reload": False,
        "reload_dirs": None,
    }


def test_serve_app_target_resolves_to_the_app_factory(uvicorn_run: RunRecorder) -> None:
    main(["serve"])

    target = uvicorn_run.calls[0][0][0]
    assert isinstance(target, str)
    module_name, _, attribute = target.partition(":")
    assert getattr(importlib.import_module(module_name), attribute) is create_app


def test_serve_reads_host_and_port_from_environment(
    monkeypatch: pytest.MonkeyPatch, uvicorn_run: RunRecorder
) -> None:
    monkeypatch.setenv("CHIGIS_HOST", "192.168.0.10")
    monkeypatch.setenv("CHIGIS_PORT", "9001")

    main(["serve"])

    assert uvicorn_run.kwargs["host"] == "192.168.0.10"
    assert uvicorn_run.kwargs["port"] == 9001


def test_command_line_options_override_environment(
    monkeypatch: pytest.MonkeyPatch, uvicorn_run: RunRecorder
) -> None:
    monkeypatch.setenv("CHIGIS_HOST", "192.168.0.10")
    monkeypatch.setenv("CHIGIS_PORT", "9001")

    main(["serve", "--host", "localhost", "--port", "9100"])

    assert uvicorn_run.kwargs["host"] == "localhost"
    assert uvicorn_run.kwargs["port"] == 9100


def test_port_option_alone_keeps_host_from_settings(
    monkeypatch: pytest.MonkeyPatch, uvicorn_run: RunRecorder
) -> None:
    monkeypatch.setenv("CHIGIS_HOST", "192.168.0.10")

    main(["serve", "--port", "9100"])

    assert uvicorn_run.kwargs["host"] == "192.168.0.10"
    assert uvicorn_run.kwargs["port"] == 9100


def test_reload_watches_only_the_package_directory(uvicorn_run: RunRecorder) -> None:
    main(["serve", "--reload"])

    assert uvicorn_run.kwargs["reload"] is True
    assert uvicorn_run.kwargs["reload_dirs"] == [str(Path(chigis.__file__).resolve().parent)]


@pytest.mark.parametrize("value", ["0", "-1", "65536", "abc", "80.5", ""])
def test_invalid_port_option_exits_with_korean_message(
    uvicorn_run: RunRecorder, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["serve", "--port", value])

    assert exit_info.value.code == 2
    assert "--port" in capsys.readouterr().err
    assert uvicorn_run.calls == []


def test_port_range_message_is_korean(
    uvicorn_run: RunRecorder, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        main(["serve", "--port", "70000"])

    assert "1~65535" in capsys.readouterr().err
    assert uvicorn_run.calls == []


def test_invalid_environment_value_is_reported_without_starting_server(
    monkeypatch: pytest.MonkeyPatch,
    uvicorn_run: RunRecorder,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("CHIGIS_PORT", "99999")

    assert main(["serve"]) == 2

    captured = capsys.readouterr()
    assert "CHIGIS_PORT" in captured.err
    assert "99999" not in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""
    assert uvicorn_run.calls == []


def test_port_option_wins_over_invalid_environment_value(
    monkeypatch: pytest.MonkeyPatch, uvicorn_run: RunRecorder
) -> None:
    monkeypatch.setenv("CHIGIS_PORT", "99999")

    assert main(["serve", "--port", "9100"]) == 0
    assert uvicorn_run.kwargs["port"] == 9100


def test_command_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])

    assert exit_info.value.code == 2
    assert capsys.readouterr().err != ""


def test_unknown_command_is_rejected() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["no-such-command"])

    assert exit_info.value.code == 2


def test_help_is_written_in_korean(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["serve", "--help"])

    assert exit_info.value.code == 0
    output = capsys.readouterr().out
    assert "--host" in output
    assert "--port" in output
    assert "--reload" in output
    assert "서버" in output


def test_console_script_points_to_cli_main() -> None:
    scripts = importlib.metadata.entry_points(group="console_scripts", name="chigis")

    assert [script.value for script in scripts] == ["chigis.cli:main"]

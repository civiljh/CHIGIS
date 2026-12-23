import logging
import re
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import chigis
from tests.support import (
    METHOD_NOT_ALLOWED_MESSAGE,
    error_envelope,
    write_manifest,
)

HEALTH_URL = "/api/v1/health"
UTC_SECONDS = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def test_health_returns_status_app_version_data_ready_and_time(client: TestClient) -> None:
    response = client.get(HEALTH_URL)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"status", "app", "version", "data_ready", "time"}
    assert body["status"] == "ok"
    assert body["app"] == "CHIGIS"
    assert body["version"] == chigis.__version__
    assert body["data_ready"] is False


def test_health_time_is_utc_iso8601_without_fraction(client: TestClient) -> None:
    value = client.get(HEALTH_URL).json()["time"]

    assert UTC_SECONDS.fullmatch(value), value
    parsed = datetime.fromisoformat(value)
    assert parsed.utcoffset() is not None
    assert abs((datetime.now(UTC) - parsed).total_seconds()) < 30


def test_package_version_matches_pyproject() -> None:
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    declared = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]

    assert chigis.__version__ == declared
    assert declared == "0.1.0"


def test_data_ready_is_false_when_data_directory_does_not_exist(
    client: TestClient, data_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert not data_dir.exists()

    with caplog.at_level(logging.WARNING):
        body = client.get(HEALTH_URL).json()

    assert body["data_ready"] is False
    # 아직 만들지 않은 것은 정상 상태이므로 경고를 남기지 않는다.
    assert caplog.records == []


def test_data_ready_is_false_without_warning_when_manifest_is_absent(
    client: TestClient, data_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (data_dir / "build").mkdir(parents=True)

    with caplog.at_level(logging.WARNING):
        body = client.get(HEALTH_URL).json()

    assert body["data_ready"] is False
    assert caplog.records == []


def test_data_ready_is_true_for_manifest_with_analysis_id(
    client: TestClient, data_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write_manifest(data_dir, '{"analysis_id": "analysis-test-0001", "extra": [1, 2]}')

    with caplog.at_level(logging.WARNING):
        body = client.get(HEALTH_URL).json()

    assert body["data_ready"] is True
    assert caplog.records == []


@pytest.mark.parametrize(
    "content",
    [
        pytest.param('{"analysis_id": "a-1"', id="broken-json"),
        pytest.param("", id="empty-file"),
        pytest.param('{"model_version": "m-1"}', id="analysis-id-missing"),
        pytest.param('{"analysis_id": ""}', id="analysis-id-empty"),
        pytest.param('{"analysis_id": "   "}', id="analysis-id-blank"),
        pytest.param('{"analysis_id": null}', id="analysis-id-null"),
        pytest.param('{"analysis_id": 12345}', id="analysis-id-number"),
        pytest.param('{"analysis_id": ["a-1"]}', id="analysis-id-list"),
        pytest.param("[]", id="json-array"),
        pytest.param('"analysis_id"', id="json-string"),
        pytest.param("null", id="json-null"),
        pytest.param("42", id="json-number"),
        pytest.param(b'{"analysis_id": "\xff\xfe"}', id="invalid-utf8"),
        pytest.param("[" * 200_000, id="nested-too-deep"),
    ],
)
def test_data_ready_is_false_and_warns_for_unusable_manifest(
    client: TestClient,
    data_dir: Path,
    caplog: pytest.LogCaptureFixture,
    content: str | bytes,
) -> None:
    manifest = write_manifest(data_dir, content)

    with caplog.at_level(logging.WARNING):
        response = client.get(HEALTH_URL)

    assert response.status_code == 200
    assert response.json()["data_ready"] is False
    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert str(manifest) in warnings[0].getMessage()
    assert "analysis-test" not in warnings[0].getMessage()


def test_data_ready_is_false_and_warns_when_manifest_is_a_directory(
    client: TestClient, data_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (data_dir / "build" / "manifest.json").mkdir(parents=True)

    with caplog.at_level(logging.WARNING):
        body = client.get(HEALTH_URL).json()

    assert body["data_ready"] is False
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


def test_data_ready_follows_the_file_without_restarting_the_app(
    client: TestClient, data_dir: Path
) -> None:
    assert client.get(HEALTH_URL).json()["data_ready"] is False

    manifest = write_manifest(data_dir, '{"analysis_id": "analysis-test-0002"}')
    assert client.get(HEALTH_URL).json()["data_ready"] is True

    manifest.write_text("{", encoding="utf-8")
    assert client.get(HEALTH_URL).json()["data_ready"] is False


def test_health_rejects_other_methods_with_json_error(client: TestClient) -> None:
    response = client.post(HEALTH_URL)

    assert response.status_code == 405
    assert "GET" in response.headers["allow"]
    assert response.json() == error_envelope("method_not_allowed", METHOD_NOT_ALLOWED_MESSAGE)

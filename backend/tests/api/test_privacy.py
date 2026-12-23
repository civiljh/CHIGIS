"""조회한 위치가 로그에 남지 않는지 확인한다. 좌표와 ID는 시험용 값이다."""

import logging
from pathlib import Path
from typing import Any

import pytest

from chigis.api import cells
from chigis.api.privacy import ACCESS_LOGGER_NAME, MASK, redact_location
from tests.api.support import client_for
from tests.store import support

ACCESS_FORMAT = '%s - "%s %s HTTP/%s" %d'  # uvicorn의 접근 로그와 같은 인자
# 코드 위치와 함께 찍히는 소스 줄에 글자가 나오지 않게 상수로 둔다.
LEAKY_MESSAGE = "129.21903 35.8347 100m_E1155100_N1761100"


@pytest.mark.parametrize(
    ("target", "redacted"),
    [
        ("/api/v1/cells/at?lon=129.21903&lat=35.8347", "/api/v1/cells/at"),
        ("/api/v1/cells/100m_E1155200_N1761100", f"/api/v1/cells/{MASK}"),
        ("/api/v1/cells/100m_E1155200_N1761100?x=1", f"/api/v1/cells/{MASK}"),
        ("//api//v1//cells//100m_E1_N1", f"/api/v1/cells/{MASK}"),
        ("/API/V1/CELLS/100m_E1_N1", f"/API/V1/CELLS/{MASK}"),
        ("/api/v1/cells/at%2F129.2", f"/api/v1/cells/{MASK}"),
        ("/api/v1/cells/", "/api/v1/cells/"),
        ("/api/v1/meta?lon=129.2", "/api/v1/meta"),
        ("/api/v1/zones/analyze", "/api/v1/zones/analyze"),
        ("/tiles/grid.pmtiles?v=R1-abc", "/tiles/grid.pmtiles?v=R1-abc"),
        ("/", "/"),
    ],
)
def test_redaction(target: str, redacted: str) -> None:
    assert redact_location(target) == redacted


def test_the_access_log_hides_the_queried_position(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client_for(tmp_path)  # 앱을 만들면 필터가 붙는다
    access = logging.getLogger(ACCESS_LOGGER_NAME)

    with caplog.at_level(logging.INFO, logger=ACCESS_LOGGER_NAME):
        access.info(
            ACCESS_FORMAT,
            "127.0.0.1:1",
            "GET",
            "/api/v1/cells/at?lon=129.21903&lat=35.8347",
            "1.1",
            200,
        )
        access.info(
            ACCESS_FORMAT,
            "127.0.0.1:1",
            "GET",
            "/api/v1/cells/100m_E1155200_N1761100",
            "1.1",
            404,
        )

    assert "129.21903" not in caplog.text
    assert "35.8347" not in caplog.text
    assert "E1155200" not in caplog.text
    assert '"GET /api/v1/cells/at HTTP/1.1" 200' in caplog.text
    assert f'"GET /api/v1/cells/{MASK} HTTP/1.1" 404' in caplog.text


def test_the_filter_is_attached_once(tmp_path: Path) -> None:
    client_for(tmp_path)
    client_for(tmp_path)

    filters = logging.getLogger(ACCESS_LOGGER_NAME).filters

    assert [type(f).__name__ for f in filters].count("AccessLogPrivacyFilter") == 1


@pytest.mark.parametrize(
    "url",
    [
        f"/api/v1/cells/{support.cell_id(1, 1)}",
        "/api/v1/cells/at?lon=129.21903&lat=35.8347",
    ],
)
def test_an_unexpected_error_logs_no_position(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    url: str,
) -> None:
    support.build_world(tmp_path)

    def explode(*_: Any) -> None:
        raise ValueError(LEAKY_MESSAGE)

    monkeypatch.setattr(cells, "build_cell_response", explode)
    monkeypatch.setattr(cells, "_find", lambda lookup: None)
    client = client_for(tmp_path)

    with caplog.at_level(logging.DEBUG):
        response = client.get(url)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    errors = "\n".join(r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR)
    assert "ValueError" in errors
    assert "129.21903" not in errors
    assert "E1155" not in errors
    assert all(r.exc_info is None for r in caplog.records)


def test_a_position_outside_leaves_no_trace(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    client = client_for(tmp_path)

    with caplog.at_level(logging.DEBUG, logger="chigis"):
        response = client.get("/api/v1/cells/at?lon=126.97812&lat=37.56654")

    assert response.status_code == 404
    assert "126.97812" not in caplog.text
    assert "37.56654" not in caplog.text


def test_an_unexpected_store_error_logs_no_cell_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(*_: Any) -> None:
        raise ValueError("unexpected")

    monkeypatch.setattr(cells, "require_snapshot", explode)
    client = client_for(tmp_path)

    with caplog.at_level(logging.DEBUG, logger="chigis"):
        response = client.get(f"/api/v1/cells/{support.cell_id(1, 1)}")

    assert response.status_code == 500
    assert "ValueError" in caplog.text
    assert support.cell_id(1, 1) not in caplog.text

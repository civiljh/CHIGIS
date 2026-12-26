"""언어 미들웨어: 헤더, 바이트 그대로의 한국어, 영어 번역, 실패했을 때 (ADR-0014)."""

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from chigis.i18n import middleware, report
from chigis.i18n.middleware import LanguageMiddleware

META = {"study_area": {"name": "경주시", "bounds": [1.5, 2]}, "limitations": [], "note": "경주시"}
UNKNOWN_TITLE = "표에 없는 시험용 제목"
PRIVATE_NAME = "시험용 비밀 구역 이름"
EN = {"Accept-Language": "en"}


def _json(payload: Any, status: int = 200) -> Any:
    async def endpoint(_: Request) -> Response:
        return JSONResponse(payload, status)

    return endpoint


async def _chunked(_: Request) -> Response:
    body = json.dumps(META, ensure_ascii=False).encode()

    async def chunks() -> AsyncIterator[bytes]:
        for start in range(0, len(body), 7):
            yield body[start : start + 7]

    return StreamingResponse(chunks(), media_type="application/json")


async def _text(_: Request) -> Response:
    return PlainTextResponse("경주시")


def _client() -> TestClient:
    routes = [
        Route("/api/v1/meta", _json(META)),
        Route("/api/v1/graph", _chunked),
        Route("/api/v1/addresses/search", _json({"query": {"name": "경주시"}})),
        Route("/api/v1/datasets", _json({"datasets": [{"title": UNKNOWN_TITLE}] * 3})),
        Route(
            "/api/v1/none",
            _json({"error": {"message": "요청한 API를 찾을 수 없습니다.", "details": None}}, 404),
        ),
        Route("/api/v1/embedding", _text),
        Route("/api/v10", _json(META)),
    ]
    app = Starlette(routes=routes)
    app.add_middleware(LanguageMiddleware)
    return TestClient(app)


@pytest.mark.parametrize("headers", [{}, {"Accept-Language": "ko"}, {"Accept-Language": "fr"}])
def test_korean_bytes_are_passed_through(headers: dict[str, str]) -> None:
    response = _client().get("/api/v1/meta", headers=headers)

    assert response.content == JSONResponse(META).body
    assert response.headers["content-language"] == "ko"
    assert response.headers["vary"] == "Accept-Language"


def test_english_translates_only_the_listed_places() -> None:
    response = _client().get("/api/v1/meta", headers=EN)

    assert response.json() == META | {"study_area": {"name": "Gyeongju", "bounds": [1.5, 2]}}
    assert response.headers["content-language"] == "en"
    assert response.headers["vary"] == "Accept-Language"
    assert response.headers["content-length"] == str(len(response.content))


def test_a_body_sent_in_pieces_is_translated_whole() -> None:
    response = _client().get("/api/v1/graph", headers=EN)

    # graph 규칙에는 study_area가 없어 그대로지만, 조각난 본문을 다시 합쳐 보낸다.
    assert response.json() == META


def test_an_error_is_translated_whatever_the_path() -> None:
    response = _client().get("/api/v1/none", headers=EN)

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "The requested API was not found."


def test_the_address_search_answer_is_not_touched() -> None:
    response = _client().get("/api/v1/addresses/search", headers=EN)

    assert response.json() == {"query": {"name": "경주시"}}
    assert response.headers["content-language"] == "en"


@pytest.mark.parametrize("path", ["/api/v1/embedding", "/api/v10"])
def test_other_responses_get_no_language_headers(path: str) -> None:
    response = _client().get(path, headers=EN)

    assert "content-language" not in response.headers
    assert "vary" not in response.headers


def test_untranslated_text_is_sent_as_is_and_logged_once_without_it(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(report, "_reported", set())

    with caplog.at_level(logging.WARNING):
        first = _client().get("/api/v1/datasets", headers=EN)
        _client().get("/api/v1/datasets", headers=EN)

    assert [item["title"] for item in first.json()["datasets"]] == [UNKNOWN_TITLE] * 3
    messages = [record.getMessage() for record in caplog.records]
    assert len([m for m in messages if "datasets:datasets[].title" in m]) == 1
    assert UNKNOWN_TITLE not in caplog.text


def test_a_broken_translation_sends_the_original_and_logs_no_content(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(document: Any, *_: Any) -> None:
        raise RuntimeError(f"{document} {PRIVATE_NAME}")

    monkeypatch.setattr(middleware, "apply_rules", explode)

    with caplog.at_level(logging.DEBUG):
        response = _client().get("/api/v1/meta", headers=EN)

    assert response.status_code == 200
    assert response.content == JSONResponse(META).body
    assert response.headers["content-language"] == "ko"
    assert "RuntimeError" in caplog.text
    assert PRIVATE_NAME not in caplog.text
    assert "경주시" not in caplog.text

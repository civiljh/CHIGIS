import logging

import pytest
from fastapi.testclient import TestClient

from tests.support import (
    API_NOT_FOUND_MESSAGE,
    EXCEPTION_SENTINEL,
    HANGUL,
    INPUT_SENTINEL,
    INTERNAL_ERROR_MESSAGE,
    METHOD_NOT_ALLOWED_MESSAGE,
    VALIDATION_MESSAGE,
    error_envelope,
)

PROBE = "/api/v1/_probe"


@pytest.mark.parametrize("path", ["/api/v1/none", "/api/none", "/api", "/api/"])
def test_unknown_api_path_returns_json_404(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == error_envelope("not_found", API_NOT_FOUND_MESSAGE)


def test_unknown_api_path_returns_json_404_for_every_method(client: TestClient) -> None:
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        response = client.request(method, "/api/v1/none")

        assert response.status_code == 404, method
        assert response.json() == error_envelope("not_found", API_NOT_FOUND_MESSAGE)


def test_wrong_method_returns_json_405_with_allow_header(client: TestClient) -> None:
    response = client.delete("/api/v1/health")

    assert response.status_code == 405
    assert "GET" in response.headers["allow"]
    assert response.json() == error_envelope("method_not_allowed", METHOD_NOT_ALLOWED_MESSAGE)


def test_validation_error_lists_fields_without_echoing_input(client: TestClient) -> None:
    response = client.post(f"{PROBE}/echo", json={"count": INPUT_SENTINEL})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == VALIDATION_MESSAGE
    details = body["error"]["details"]
    assert {item["field"] for item in details} == {"body.name", "body.count"}
    for item in details:
        assert set(item) == {"field", "reason"}
        assert HANGUL.search(item["reason"]), item
    assert INPUT_SENTINEL not in response.text


def test_validation_error_for_query_parameter_uses_query_prefix(client: TestClient) -> None:
    response = client.get(f"{PROBE}/query", params={"lon": "9876.5"})

    assert response.status_code == 422
    details = response.json()["error"]["details"]
    assert [item["field"] for item in details] == ["query.lon"]
    assert HANGUL.search(details[0]["reason"])
    assert "9876" not in response.text


def test_validation_error_for_missing_query_parameter(client: TestClient) -> None:
    response = client.get(f"{PROBE}/query")

    assert response.status_code == 422
    assert [item["field"] for item in response.json()["error"]["details"]] == ["query.lon"]


def test_malformed_json_body_returns_validation_error_without_echo(client: TestClient) -> None:
    response = client.post(
        f"{PROBE}/echo",
        content=f'{{"name": "{INPUT_SENTINEL}", ',
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"] == [
        {"field": "body", "reason": "JSON 형식이 올바르지 않습니다."}
    ]
    assert INPUT_SENTINEL not in response.text


def test_unexpected_exception_returns_generic_500_and_is_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR):
        response = client.get(f"{PROBE}/boom")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == error_envelope("internal_error", INTERNAL_ERROR_MESSAGE)
    for leaked in (EXCEPTION_SENTINEL, "RuntimeError", "Traceback"):
        assert leaked not in response.text
    logged = [
        record
        for record in caplog.records
        if record.exc_info is not None and EXCEPTION_SENTINEL in str(record.exc_info[1])
    ]
    assert logged, "예외 내용은 서버 로그에 남아야 한다"


def test_app_error_is_rendered_in_the_common_format(client: TestClient) -> None:
    response = client.get(f"{PROBE}/app-error")

    assert response.status_code == 409
    assert response.json() == error_envelope(
        "probe_failed", "테스트용 오류입니다.", {"retry": False}
    )


def test_other_http_exceptions_use_the_common_format_without_detail(client: TestClient) -> None:
    response = client.get(f"{PROBE}/teapot")

    assert response.status_code == 418
    body = response.json()
    assert body["error"]["code"] == "http_error"
    assert body["error"]["details"] is None
    assert HANGUL.search(body["error"]["message"])
    assert EXCEPTION_SENTINEL not in response.text


def test_openapi_documents_the_error_schema(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()

    components = schema["components"]["schemas"]
    assert set(components["ErrorResponse"]["properties"]) == {"error"}
    assert set(components["ErrorBody"]["properties"]) == {"code", "message", "details"}
    assert "HTTPValidationError" not in components
    for path in ("/api/v1/health", f"{PROBE}/echo"):
        operation = next(iter(schema["paths"][path].values()))
        for status in ("404", "405", "422", "500"):
            content = operation["responses"][status]["content"]["application/json"]
            assert content["schema"]["$ref"].endswith("/ErrorResponse"), (path, status)


def test_only_the_first_hundred_problems_are_listed(client: TestClient) -> None:
    extra = {f"k{number}": 1 for number in range(150)}

    many = client.post("/api/v1/zones/analyze", json=extra)
    few = client.post("/api/v1/zones/analyze", json={"k0": 1})

    assert many.status_code == few.status_code == 422
    assert len(many.json()["error"]["details"]) == 100
    # 필수 항목 3개와 모르는 항목 1개
    assert [item["field"] for item in few.json()["error"]["details"]] == [
        "body.name",
        "body.geometry",
        "body.conditions",
        "body.k0",
    ]

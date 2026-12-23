from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.routing import Route

import chigis
from chigis.api.app import create_app
from tests.support import error_envelope


def test_create_app_reads_settings_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CHIGIS_FRONTEND_DIR", str(tmp_path / "front"))

    app = create_app()

    assert app.state.settings.data_dir == tmp_path / "data"
    assert app.state.settings.frontend_dir == tmp_path / "front"


def test_every_route_lives_under_api(app: FastAPI, client: TestClient) -> None:
    # FastAPI는 include_router로 붙인 라우터를 내부 객체로 감싸므로, 경로가 보이는 일반 라우트는
    # app.routes에서, API 경로는 OpenAPI 스키마에서 확인한다.
    plain_paths = [route.path for route in app.routes if isinstance(route, Route)]
    api_paths = list(client.get("/api/openapi.json").json()["paths"])

    assert sorted(plain_paths) == ["/api/docs", "/api/openapi.json"]
    assert "/api/v1/health" in api_paths
    assert all(path.startswith("/api/v1/") for path in api_paths), api_paths


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_default_documentation_paths_are_not_registered(client: TestClient, path: str) -> None:
    response = client.get(path)

    # 화면이 없는 상태이므로 FastAPI 기본 문서가 아니라 화면 안내(503)가 나와야 한다.
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "frontend_not_built"


def test_openapi_metadata(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()

    assert schema["info"]["version"] == chigis.__version__
    assert client.get("/api/docs").status_code == 200


def test_cors_is_not_enabled(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Origin": "http://other.example"})
    preflight = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://other.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert not any(name.lower().startswith("access-control-") for name in response.headers)
    assert preflight.status_code == 405
    assert preflight.json() == error_envelope(
        "method_not_allowed", "허용되지 않은 요청 방식입니다."
    )
    assert not any(name.lower().startswith("access-control-") for name in preflight.headers)

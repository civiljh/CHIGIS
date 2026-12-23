from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chigis.config import Settings
from tests.support import (
    API_FILE_MARKER,
    API_NOT_FOUND_MESSAGE,
    ASSET_MARKER,
    FRONTEND_NOT_BUILT_MESSAGE,
    HOME_MARKER,
    METHOD_NOT_ALLOWED_MESSAGE,
    NOT_FOUND_PAGE_MARKER,
    OUTSIDE_FILE_MARKER,
    PAGE_NOT_FOUND_MESSAGE,
    REPORT_MARKER,
    PathRecorder,
    build_frontend,
    error_envelope,
    make_app,
    make_client,
)

# (클라이언트가 보낸 경로, 앱이 받는 경로). 인코딩된 점은 서버가 풀어서 앱에 전달한다.
API_PATH_VARIANTS = [
    pytest.param("/api", "/api", id="api-root"),
    pytest.param("/api/", "/api/", id="api-root-slash"),
    pytest.param("/api/data.json", "/api/data.json", id="file-under-api"),
    pytest.param("/api/index.html", "/api/index.html", id="index-under-api"),
    pytest.param("/api/v1/none", "/api/v1/none", id="directory-under-api"),
    pytest.param("/api/v1/none/", "/api/v1/none/", id="directory-under-api-slash"),
    pytest.param("/API/data.json", "/API/data.json", id="upper-case"),
    # 앞의 //는 호스트로 해석되므로 절대 주소로 보낸다.
    # 리터럴 /./ 는 클라이언트가 접으므로 인코딩해서 보낸다.
    pytest.param("http://testserver//api/data.json", "//api/data.json", id="double-slash"),
    pytest.param("/%2e/api/data.json", "/./api/data.json", id="dot-segment"),
    pytest.param("/x/%2e%2e/api/data.json", "/x/../api/data.json", id="parent-segment"),
    pytest.param("/api/%2e%2e/api/data.json", "/api/../api/data.json", id="parent-inside-api"),
]


def test_root_serves_index_html(client_with_frontend: TestClient) -> None:
    response = client_with_frontend.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert HOME_MARKER in response.text


def test_trailing_slash_directory_serves_its_index_html(client_with_frontend: TestClient) -> None:
    response = client_with_frontend.get("/report/")

    assert response.status_code == 200
    assert REPORT_MARKER in response.text
    assert HOME_MARKER not in response.text


def test_directory_without_trailing_slash_redirects_to_slash(
    client_with_frontend: TestClient,
) -> None:
    response = client_with_frontend.get("/report", follow_redirects=False)

    assert response.status_code in (301, 302, 307, 308)
    assert response.headers["location"].endswith("/report/")


def test_static_assets_are_served(client_with_frontend: TestClient) -> None:
    response = client_with_frontend.get("/_next/static/app.js")

    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    assert ASSET_MARKER in response.text


def test_head_request_returns_headers_only(client_with_frontend: TestClient) -> None:
    response = client_with_frontend.head("/")

    assert response.status_code == 200
    assert response.content == b""


def test_unknown_page_serves_404_html_when_present(client_with_frontend: TestClient) -> None:
    response = client_with_frontend.get("/no-such-page/")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert NOT_FOUND_PAGE_MARKER in response.text


def test_unknown_page_without_404_html_returns_json_without_api_wording(
    settings: Settings, frontend_dir: Path
) -> None:
    build_frontend(frontend_dir)
    (frontend_dir / "404.html").unlink()

    response = make_client(settings).get("/no-such-page/")

    assert response.status_code == 404
    assert response.json() == error_envelope("not_found", PAGE_NOT_FOUND_MESSAGE)
    assert "API" not in response.json()["error"]["message"]


def test_post_to_a_page_returns_json_405(client_with_frontend: TestClient) -> None:
    response = client_with_frontend.post("/")

    assert response.status_code == 405
    assert response.json() == error_envelope("method_not_allowed", METHOD_NOT_ALLOWED_MESSAGE)


def test_null_byte_in_path_is_not_a_server_error(client_with_frontend: TestClient) -> None:
    response = client_with_frontend.get("/%00")

    assert response.status_code == 404


@pytest.mark.parametrize(("sent", "received"), API_PATH_VARIANTS)
def test_api_paths_never_reach_static_files(
    settings: Settings, frontend_dir: Path, sent: str, received: str
) -> None:
    build_frontend(frontend_dir)
    recorder = PathRecorder(make_app(settings))
    client = TestClient(recorder, raise_server_exceptions=False)

    response = client.get(sent, follow_redirects=False)

    assert recorder.paths[-1] == received, "테스트가 의도한 경로가 앱에 전달되지 않았다"
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == error_envelope("not_found", API_NOT_FOUND_MESSAGE)
    assert API_FILE_MARKER not in response.text


def test_api_path_that_only_shares_a_prefix_is_a_normal_page(
    settings: Settings, frontend_dir: Path
) -> None:
    build_frontend(frontend_dir)
    page = frontend_dir / "apiary" / "index.html"
    page.parent.mkdir()
    page.write_text("APIARY-PAGE-MARKER", encoding="utf-8")

    response = make_client(settings).get("/apiary/")

    assert response.status_code == 200
    assert "APIARY-PAGE-MARKER" in response.text


def test_api_routes_still_work_when_frontend_is_present(client_with_frontend: TestClient) -> None:
    health = client_with_frontend.get("/api/v1/health")
    docs = client_with_frontend.get("/api/docs")
    schema = client_with_frontend.get("/api/openapi.json")

    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert docs.status_code == 200
    assert docs.headers["content-type"].startswith("text/html")
    assert schema.status_code == 200


def test_wrong_method_on_api_route_is_json_405_even_when_frontend_is_present(
    client_with_frontend: TestClient,
) -> None:
    response = client_with_frontend.post("/api/v1/health")

    assert response.status_code == 405
    assert response.json() == error_envelope("method_not_allowed", METHOD_NOT_ALLOWED_MESSAGE)


def test_routes_added_after_app_creation_are_not_shadowed_by_frontend(
    client_with_frontend: TestClient,
) -> None:
    # make_client()가 앱을 만든 뒤에 _probe 경로를 붙인다. 화면 제공이 이런 경로를 가리면 안 된다.
    response = client_with_frontend.get("/api/v1/_probe/app-error")

    assert response.status_code == 409


@pytest.mark.parametrize(
    "sent",
    [
        pytest.param("/%2e%2e/outside.txt", id="encoded-dots"),
        pytest.param("/..%2foutside.txt", id="encoded-slash"),
        pytest.param("/%2e%2e%2foutside.txt", id="fully-encoded"),
        pytest.param("/report/%2e%2e/%2e%2e/outside.txt", id="from-subdirectory"),
        pytest.param("/_next/static/%2e%2e/%2e%2e/%2e%2e/outside.txt", id="from-deep-directory"),
    ],
)
def test_parent_directory_segments_cannot_escape_the_frontend_dir(
    tmp_path: Path, settings: Settings, frontend_dir: Path, sent: str
) -> None:
    build_frontend(frontend_dir)
    (tmp_path / "outside.txt").write_text(OUTSIDE_FILE_MARKER, encoding="utf-8")
    recorder = PathRecorder(make_app(settings))
    client = TestClient(recorder, raise_server_exceptions=False)

    response = client.get(sent)

    assert ".." in recorder.paths[-1], "'..'가 앱까지 전달되지 않아 테스트가 의미가 없다"
    assert response.status_code == 404
    assert OUTSIDE_FILE_MARKER not in response.text


def test_symlink_pointing_outside_is_not_followed(
    tmp_path: Path, settings: Settings, frontend_dir: Path
) -> None:
    build_frontend(frontend_dir)
    outside = tmp_path / "outside.txt"
    outside.write_text(OUTSIDE_FILE_MARKER, encoding="utf-8")
    try:
        (frontend_dir / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("이 환경에서는 심볼릭 링크를 만들 수 없다")

    response = make_client(settings).get("/link.txt")

    assert response.status_code == 404
    assert OUTSIDE_FILE_MARKER not in response.text


def test_missing_frontend_dir_returns_503_for_pages(client: TestClient) -> None:
    for path in ("/", "/report/", "/anything"):
        response = client.get(path)

        assert response.status_code == 503, path
        assert response.headers["content-type"].startswith("application/json")
        assert response.json() == error_envelope("frontend_not_built", FRONTEND_NOT_BUILT_MESSAGE)


def test_frontend_dir_without_index_html_counts_as_not_built(
    settings: Settings, frontend_dir: Path
) -> None:
    frontend_dir.mkdir()
    (frontend_dir / "stray.txt").write_text("not a build", encoding="utf-8")

    response = make_client(settings).get("/")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "frontend_not_built"


def test_api_keeps_working_and_unknown_api_path_is_404_when_frontend_is_missing(
    client: TestClient,
) -> None:
    health = client.get("/api/v1/health")
    unknown = client.get("/api/v1/none")

    assert health.status_code == 200
    assert unknown.status_code == 404
    assert unknown.json() == error_envelope("not_found", API_NOT_FOUND_MESSAGE)


def test_frontend_presence_is_decided_when_the_app_is_created(
    settings: Settings, frontend_dir: Path
) -> None:
    # 503 안내문이 "서버를 다시 시작하세요"라고 말하는 것과 같은 동작이다.
    client = make_client(settings)
    assert client.get("/").status_code == 503

    build_frontend(frontend_dir)
    assert client.get("/").status_code == 503
    assert HOME_MARKER in make_client(settings).get("/").text

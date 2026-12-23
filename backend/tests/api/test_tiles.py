"""지도 파일 `GET /tiles/{파일}` (docs/API.md 2장). 파일 내용은 시험용 바이트다."""

import hashlib
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chigis.config import Settings
from tests.api.support import client_for
from tests.store import support
from tests.support import PathRecorder, error_envelope, make_app

GRID = support.tile_content("grid.pmtiles")
SIZE = len(GRID)
ETAG = f'"{hashlib.sha256(GRID).hexdigest()}"'
# 주소의 v는 파일 내용의 SHA-256 앞 12자리다(docs/API.md 2장).
VERSION = hashlib.sha256(GRID).hexdigest()[:12]
BOUNDARY_VERSION = hashlib.sha256(support.tile_content("boundary.geojson")).hexdigest()[:12]
IMMUTABLE = "public, max-age=31536000, immutable"
FILE_NOT_FOUND = error_envelope("not_found", "요청한 지도 파일을 찾을 수 없습니다.")


@pytest.mark.parametrize("name", support.TILE_NAMES)
def test_each_file_is_served_whole(built: TestClient, name: str) -> None:
    data = support.tile_content(name)

    response = built.get(f"/tiles/{name}")

    assert response.status_code == 200
    assert response.content == data
    expected = "application/vnd.pmtiles" if name.endswith("pmtiles") else "application/geo+json"
    assert response.headers["content-type"] == expected
    assert response.headers["etag"] == f'"{hashlib.sha256(data).hexdigest()}"'
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["content-length"] == str(len(data))


@pytest.mark.parametrize(
    ("query", "cache"),
    [
        (f"?v={VERSION}", IMMUTABLE),
        ("", "no-cache"),
        ("?v=", "no-cache"),
        (f"?v={support.DEFAULT_ID}", "no-cache"),  # 분석 ID는 파일의 판이 아니다
        (f"?v={BOUNDARY_VERSION}", "no-cache"),  # 다른 파일의 값
        (f"?v={VERSION[:11]}", "no-cache"),
        (f"?v={VERSION.upper()}", "no-cache"),
        (f"?v={hashlib.sha256(GRID).hexdigest()}", "no-cache"),
    ],
)
def test_only_the_current_file_hash_is_immutable(built: TestClient, query: str, cache: str) -> None:
    response = built.get(f"/tiles/grid.pmtiles{query}")

    assert response.headers["cache-control"] == cache


@pytest.mark.parametrize(
    ("header", "start", "end"),
    [
        ("bytes=0-99", 0, 99),
        ("bytes=0-0", 0, 0),
        ("bytes=100-", 100, SIZE - 1),
        ("bytes=-10", SIZE - 10, SIZE - 1),
        (f"bytes={SIZE - 4}-100000", SIZE - 4, SIZE - 1),
        ("bytes=-100000", 0, SIZE - 1),
        ("Bytes= 7-9 ", 7, 9),
    ],
)
def test_one_range_is_partial_content(built: TestClient, header: str, start: int, end: int) -> None:
    response = built.get("/tiles/grid.pmtiles", headers={"Range": header})

    assert response.status_code == 206
    assert response.headers["content-range"] == f"bytes {start}-{end}/{SIZE}"
    assert response.content == GRID[start : end + 1]
    assert response.headers["content-length"] == str(end - start + 1)
    assert response.headers["etag"] == ETAG
    assert response.headers["content-type"] == "application/vnd.pmtiles"


@pytest.mark.parametrize("header", ["bytes=0-1,5-6", "items=0-1", "bytes"])
def test_other_range_forms_get_the_whole_file(built: TestClient, header: str) -> None:
    response = built.get("/tiles/grid.pmtiles", headers={"Range": header})

    assert response.status_code == 200
    assert response.content == GRID


@pytest.mark.parametrize(
    "header",
    [
        f"bytes={SIZE}-",
        f"bytes={SIZE + 5}-{SIZE + 9}",
        "bytes=10-5",
        "bytes=-0",
        "bytes=-",
        "bytes=",
        "bytes=abc",
        "bytes=1.5-3",
        "bytes=" + "9" * 5000 + "-",
    ],
)
def test_a_bad_range_is_416_with_the_size(built: TestClient, header: str) -> None:
    response = built.get("/tiles/grid.pmtiles", headers={"Range": header})

    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{SIZE}"
    assert response.json() == error_envelope(
        "range_not_satisfiable", "요청한 범위를 처리할 수 없습니다."
    )


@pytest.mark.parametrize(("condition", "status"), [(ETAG, 206), ('"other"', 200)])
def test_if_range_keeps_old_parts_from_mixing(
    built: TestClient, condition: str, status: int
) -> None:
    response = built.get(
        "/tiles/grid.pmtiles", headers={"Range": "bytes=0-9", "If-Range": condition}
    )

    assert response.status_code == status


@pytest.mark.parametrize("condition", [ETAG, f"W/{ETAG}", f'"x", {ETAG}', "*"])
def test_an_unchanged_file_is_304(built: TestClient, condition: str) -> None:
    response = built.get(
        f"/tiles/grid.pmtiles?v={VERSION}",
        headers={"If-None-Match": condition, "Range": "bytes=0-9"},
    )

    assert response.status_code == 304
    assert response.content == b""
    assert response.headers["etag"] == ETAG
    assert response.headers["cache-control"] == IMMUTABLE


def test_another_etag_gets_the_file(built: TestClient) -> None:
    response = built.get("/tiles/grid.pmtiles", headers={"If-None-Match": '"other"'})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "name",
    [
        "",
        "manifest.json",
        "risk.parquet",
        "context.gpkg",
        "tiles/grid.pmtiles",
        "grid.pmtiles/x",
        "GRID.PMTILES",
    ],
)
def test_other_names_are_not_found(built: TestClient, name: str) -> None:
    response = built.get(f"/tiles/{name}")

    assert (response.status_code, response.json()) == (404, FILE_NOT_FOUND)


@pytest.mark.parametrize(
    "sent",
    [
        "/tiles/%2e%2e/manifest.json",
        "/tiles/..%2fmanifest.json",
        "/tiles/%2e%2e%2f%2e%2e%2fcatalog%2fdatasets.json",
        "/tiles/grid.pmtiles%2f..%2f..%2fmanifest.json",
        "/tiles/%2fetc%2fpasswd",
    ],
)
def test_path_traversal_is_not_found(built_dir: Path, sent: str) -> None:
    settings = Settings(_env_file=None, data_dir=built_dir, frontend_dir=built_dir / "none")
    recorder = PathRecorder(make_app(settings))
    client = TestClient(recorder, raise_server_exceptions=False)

    response = client.get(sent)

    assert ".." in recorder.paths[-1] or "//" in recorder.paths[-1], "경로가 그대로 전달돼야 한다"
    assert (response.status_code, response.json()) == (404, FILE_NOT_FOUND)


def test_names_are_checked_before_the_result(empty_dir: Path) -> None:
    client = client_for(empty_dir)

    wrong = client.get("/tiles/manifest.json")
    right = client.get("/tiles/grid.pmtiles", headers={"Range": "bytes=0-1"})

    assert (wrong.status_code, wrong.json()) == (404, FILE_NOT_FOUND)
    assert right.status_code == 503
    assert right.json()["error"]["code"] == "data_not_ready"


def test_a_changed_file_is_not_served(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    support.build_world(tmp_path)
    path = tmp_path / "build" / "tiles" / "grid.pmtiles"
    path.write_bytes(path.read_bytes() + b"tail")

    with caplog.at_level(logging.ERROR):
        response = client_for(tmp_path).get("/tiles/boundary.geojson")

    assert response.status_code == 503
    assert "grid.pmtiles" in caplog.text


def test_a_rebuilt_result_serves_the_new_file(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    client = client_for(tmp_path)
    url = f"/tiles/grid.pmtiles?v={hashlib.sha256(GRID + b'new').hexdigest()[:12]}"
    old = client.get(url)
    world = support.build_world(tmp_path, support.World(analysis_id="R1-test000002"))
    (tmp_path / "build" / "tiles" / "grid.pmtiles").write_bytes(GRID + b"new")
    support.write_manifest(tmp_path, world)

    new = client.get(url)

    assert old.headers["cache-control"] == "no-cache"
    assert new.headers["cache-control"] == IMMUTABLE
    assert new.content == GRID + b"new"
    assert new.headers["etag"] != old.headers["etag"]


def test_tiles_are_not_part_of_the_api_schema(built: TestClient) -> None:
    paths = built.get("/api/openapi.json").json()["paths"]

    assert not [path for path in paths if path.startswith("/tiles")]


def test_only_get_is_allowed(built: TestClient) -> None:
    response = built.post("/tiles/grid.pmtiles")

    assert response.status_code == 405


def test_a_map_only_rebuild_changes_only_that_files_address(tmp_path: Path) -> None:
    """지도 자료만 다시 만들면 분석 ID는 그대로다. 그래도 바뀐 파일의 주소는 달라져야 한다."""
    world = support.build_world(tmp_path)
    client = client_for(tmp_path)
    before = client.get("/api/v1/meta").json()
    (tmp_path / "build" / "tiles" / "grid.pmtiles").write_bytes(GRID + b"new")
    support.write_manifest(tmp_path, world)

    after = client.get("/api/v1/meta").json()

    assert after["analysis"]["analysis_id"] == before["analysis"]["analysis_id"]
    changed = {
        key
        for key, layer in after["layers"].items()
        if layer["url"] != before["layers"][key]["url"]
    }
    assert changed == {"grid"}
    stale = client.get(before["layers"]["grid"]["url"])
    assert stale.headers["cache-control"] == "no-cache"
    assert stale.content == GRID + b"new"
    for layer in after["layers"].values():
        assert client.get(layer["url"]).headers["cache-control"] == IMMUTABLE

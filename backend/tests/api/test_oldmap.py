"""옛 지도 읽기의 주소와 타일 둘. 결과 파일은 시험용 가짜다."""

import hashlib
from pathlib import Path

import pytest

from chigis.api import oldmap
from chigis.api.tiles import FILE_NOT_FOUND_MESSAGE
from tests.api.support import client_for
from tests.oldmap.test_result import write_result
from tests.support import error_envelope

URL = "/api/v1/oldmap"
TILES = {"/tiles/oldmap.pmtiles": b"land", "/tiles/oldmap-symbols.pmtiles": b"symbols"}
UNAVAILABLE = error_envelope("data_not_ready", oldmap.UNAVAILABLE_MESSAGE)


@pytest.mark.parametrize("url", TILES)
def test_without_a_result_the_tiles_are_not_found(url: str, tmp_path: Path) -> None:
    client = client_for(tmp_path / "data")

    response = client.get(url)

    assert client.get(URL).json() == {"available": False, "result": None}
    assert response.status_code == 404
    assert response.json() == error_envelope("not_found", FILE_NOT_FOUND_MESSAGE)


def test_the_result_is_served_with_the_class_key(tmp_path: Path) -> None:
    write_result(tmp_path)

    body = client_for(tmp_path).get(URL).json()

    assert body["available"] is True
    assert body["result"]["sample"]["old"][0]["class"] == "paddy"
    assert body["result"]["sample"]["now"][0]["class"] == "paddy"


@pytest.mark.parametrize("url", TILES)
def test_tiles_are_served_with_etag_and_ranges(url: str, tmp_path: Path) -> None:
    write_result(tmp_path)
    client = client_for(tmp_path)
    content = TILES[url]
    sha256 = hashlib.sha256(content).hexdigest()

    whole = client.get(url)
    pinned = client.get(url, params={"v": sha256[:12]})
    part = client.get(url, headers={"Range": "bytes=0-1"})
    same = client.get(url, headers={"If-None-Match": f'"{sha256}"'})

    assert (whole.status_code, whole.content) == (200, content)
    assert whole.headers["content-type"] == "application/vnd.pmtiles"
    assert whole.headers["etag"] == f'"{sha256}"'
    assert "immutable" not in whole.headers["cache-control"]
    assert "immutable" in pinned.headers["cache-control"]
    assert (part.status_code, part.content) == (206, content[:2])
    assert part.headers["content-range"] == f"bytes 0-1/{len(content)}"
    assert (same.status_code, same.content) == (304, b"")


@pytest.mark.parametrize("url", TILES)
def test_a_changed_tile_file_is_refused(url: str, tmp_path: Path) -> None:
    write_result(tmp_path)
    (tmp_path / "oldmap" / url.removeprefix("/tiles/")).write_bytes(b"other")

    response = client_for(tmp_path).get(url)

    assert (response.status_code, response.json()) == (503, UNAVAILABLE)


def test_a_broken_document_is_refused_everywhere(tmp_path: Path) -> None:
    write_result(tmp_path)
    (tmp_path / "oldmap" / "oldmap.json").write_text('{"schema_version": 1}', encoding="utf-8")
    client = client_for(tmp_path)

    for url in (URL, *TILES):
        response = client.get(url)
        assert (response.status_code, response.json()) == (503, UNAVAILABLE), url

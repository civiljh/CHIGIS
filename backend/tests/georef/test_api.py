"""`GET /api/v1/georef`와 `GET /tiles/georef.pmtiles`. 타일 내용은 읽지 않으므로 임의의 바이트다."""

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

import pytest

from tests.api.support import client_for

URL = "/api/v1/georef"
TILES = "/tiles/georef.pmtiles"
SAMPLE = Path(__file__).resolve().parents[1] / "api" / "extension_samples" / "georef.json"
CONTENT = bytes(range(256)) * 3
UNAVAILABLE_CODE = "data_not_ready"


def write_result(data_dir: Path, *, content: bytes = CONTENT) -> Path:
    folder = data_dir / "georef"
    folder.mkdir(parents=True, exist_ok=True)
    document: dict[str, Any] = json.loads(SAMPLE.read_text("utf-8"))
    document["tiles"] |= {
        "sha256": hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content),
    }
    (folder / "georef.json").write_text(json.dumps(document, ensure_ascii=False), "utf-8")
    (folder / "georef.pmtiles").write_bytes(content)
    return folder


def test_without_a_result_there_is_nothing_to_serve(tmp_path: Path) -> None:
    client = client_for(tmp_path / "data")

    described = client.get(URL)
    tiles = client.get(TILES)

    assert described.json() == {"available": False, "result": None}
    assert (tiles.status_code, tiles.json()["error"]["code"]) == (404, "not_found")


def test_the_tiles_are_served_like_the_other_map_files(tmp_path: Path) -> None:
    write_result(tmp_path / "data")
    client = client_for(tmp_path / "data")
    digest = hashlib.sha256(CONTENT).hexdigest()

    whole = client.get(f"{TILES}?v={digest[:12]}")
    part = client.get(TILES, headers={"Range": "bytes=0-99"})
    unchanged = client.get(TILES, headers={"If-None-Match": f'"{digest}"'})

    assert (whole.status_code, whole.content) == (200, CONTENT)
    assert whole.headers["content-type"] == "application/vnd.pmtiles"
    assert whole.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert (part.status_code, part.content) == (206, CONTENT[:100])
    assert unchanged.status_code == 304
    assert client.get(f"{TILES}?v=old").headers["cache-control"] == "no-cache"
    assert client.get(URL).json()["available"] is True
    # 분석 결과가 없어도 된다.
    assert client.get("/api/v1/meta").status_code == 503


@pytest.mark.parametrize("how", ["changed", "short", "missing"])
def test_tiles_that_differ_from_the_record_are_503_not_empty(
    tmp_path: Path, how: str, caplog: pytest.LogCaptureFixture
) -> None:
    folder = write_result(tmp_path / "data")
    path = folder / "georef.pmtiles"
    if how == "changed":
        path.write_bytes(CONTENT[:-1] + b"x")
    elif how == "short":
        path.write_bytes(CONTENT[:-1])
    else:
        path.unlink()
    client = client_for(tmp_path / "data")

    with caplog.at_level(logging.ERROR, logger="chigis.georef.result"):
        first = client.get(TILES)
        second = client.get(TILES)

    for response in (first, second):
        assert response.status_code == 503
        assert response.json()["error"]["code"] == UNAVAILABLE_CODE
        assert "python -m chigis.georef" in response.json()["error"]["message"]
        assert str(tmp_path) not in response.text
    assert len(caplog.records) == 1
    assert str(tmp_path) not in caplog.text
    # 결과 문서 자체는 읽을 수 있다.
    assert client.get(URL).json()["available"] is True


def test_a_broken_document_makes_both_addresses_503(tmp_path: Path) -> None:
    folder = write_result(tmp_path / "data")
    (folder / "georef.json").write_text("{", "utf-8")
    client = client_for(tmp_path / "data")

    assert client.get(URL).status_code == 503
    assert client.get(TILES).status_code == 503


def test_a_running_server_sees_new_and_removed_files(tmp_path: Path) -> None:
    client = client_for(tmp_path / "data")
    assert client.get(TILES).status_code == 404

    folder = write_result(tmp_path / "data")
    assert client.get(TILES).content == CONTENT

    write_result(tmp_path / "data", content=b"second tiles")
    assert client.get(TILES).content == b"second tiles"

    (folder / "georef.json").unlink()
    assert client.get(TILES).status_code == 404
    assert client.get(URL).json() == {"available": False, "result": None}

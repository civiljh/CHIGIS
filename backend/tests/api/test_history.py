"""과거 지도 API. 가짜 도엽으로 만든 결과를 쓰며 분석 결과(manifest.json)는 없다."""

import hashlib
import json
import logging
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from chigis.api.history import UNAVAILABLE_MESSAGE
from chigis.histmap.build import build_history_map
from chigis.histmap.texts import ATTRIBUTION, NOTES, TITLE
from tests.api.support import assert_same_shape, client_for, strict_json
from tests.histmap.support import fake_atlas, write_world
from tests.support import error_envelope

URL = "/api/v1/history-map"
TILES = "/tiles/history.pmtiles"
UNAVAILABLE = error_envelope("data_not_ready", UNAVAILABLE_MESSAGE)
NOT_FOUND = error_envelope("not_found", "요청한 지도 파일을 찾을 수 없습니다.")
IMMUTABLE = "public, max-age=31536000, immutable"
# HIST-001 지시서의 응답 예시(키의 이름과 순서, 값의 종류).
EXAMPLE: dict[str, Any] = {
    "available": True,
    "map": {
        "title": "1:50,000 지형도 (1914–1915년 측도, 1936–1937년 수정)",
        "tiles": {
            "url": "/tiles/history.pmtiles?v=abc",
            "min_zoom": 9,
            "max_zoom": 14,
            "tile_size": 512,
            "bounds": [129.0, 35.6, 129.5, 36.0],
        },
        "sheets": [
            {
                "id": "jx966fj0824",
                "name": "慶州",
                "name_ko": "경주",
                "surveyed": 1915,
                "revised": 1936,
                "source_url": "https://purl.stanford.edu/jx966fj0824",
            }
        ],
        "position_check": {"points": 11, "median_m": 32, "max_m": 68},
        "land_covered_percent": 91.1,
        "attribution": ["…"],
        "license": "…",
        "retrieved_at": "…",
        "notes": ["…"],
    },
}


@pytest.fixture(scope="module")
def made_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("history") / "data"
    write_world(data_dir)
    build_history_map(data_dir, fake_atlas(), quality=80)
    return data_dir


@pytest.fixture
def made(made_dir: Path) -> TestClient:
    return client_for(made_dir)


@pytest.fixture
def copied(tmp_path: Path, made_dir: Path) -> Path:
    data_dir = tmp_path / "data"
    shutil.copytree(made_dir / "histmap", data_dir / "histmap")
    return data_dir


def tiles_bytes(data_dir: Path) -> bytes:
    return (data_dir / "histmap" / "history.pmtiles").read_bytes()


def test_without_a_built_map_the_layer_is_not_available(tmp_path: Path) -> None:
    client = client_for(tmp_path / "data")

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {"available": False, "map": None}
    tiles = client.get(TILES)
    assert (tiles.status_code, tiles.json()) == (404, NOT_FOUND)


def test_the_map_is_described_without_analysis_results(made: TestClient, made_dir: Path) -> None:
    response = made.get(URL)

    assert response.status_code == 200
    body = strict_json(response.text)
    assert_same_shape(EXAMPLE, body)
    found = body["map"]
    version = hashlib.sha256(tiles_bytes(made_dir)).hexdigest()[:12]
    assert found["title"] == TITLE
    assert found["tiles"]["url"] == f"{TILES}?v={version}"
    assert (found["tiles"]["min_zoom"], found["tiles"]["max_zoom"]) == (9, 14)
    assert found["position_check"] == {"points": 2, "median_m": 30, "max_m": 30}
    assert found["attribution"] == list(ATTRIBUTION)
    assert found["notes"] == list(NOTES)
    assert found["license"] == "Public Domain Mark 1.0"
    document = json.loads((made_dir / "histmap" / "history.json").read_text("utf-8"))
    assert found["land_covered_percent"] == document["land_covered_percent"]
    # 분석 결과가 없어도 된다.
    assert made.get("/api/v1/meta").status_code == 503


def test_the_tiles_are_served_like_the_other_map_files(made: TestClient, made_dir: Path) -> None:
    data = tiles_bytes(made_dir)
    etag = f'"{hashlib.sha256(data).hexdigest()}"'
    version = hashlib.sha256(data).hexdigest()[:12]

    whole = made.get(f"{TILES}?v={version}")
    partial = made.get(TILES, headers={"Range": "bytes=0-126"})
    unchanged = made.get(TILES, headers={"If-None-Match": etag})
    outside = made.get(TILES, headers={"Range": f"bytes={len(data)}-"})

    assert (whole.status_code, whole.content) == (200, data)
    assert whole.headers["content-type"] == "application/vnd.pmtiles"
    assert whole.headers["etag"] == etag
    assert whole.headers["cache-control"] == IMMUTABLE
    assert whole.headers["accept-ranges"] == "bytes"
    assert (partial.status_code, partial.content) == (206, data[:127])
    assert partial.headers["content-range"] == f"bytes 0-126/{len(data)}"
    assert partial.headers["cache-control"] == "no-cache"
    assert unchanged.status_code == 304
    assert outside.status_code == 416
    assert made.get(f"{TILES}?v=old").headers["cache-control"] == "no-cache"


def damage(data_dir: Path, how: str) -> None:
    folder = data_dir / "histmap"
    if how == "tiles-changed":
        content = bytearray((folder / "history.pmtiles").read_bytes())
        content[-1] ^= 1
        (folder / "history.pmtiles").write_bytes(bytes(content))
    elif how == "tiles-short":
        (folder / "history.pmtiles").write_bytes((folder / "history.pmtiles").read_bytes()[:-1])
    elif how == "tiles-missing":
        (folder / "history.pmtiles").unlink()
    elif how == "json-broken":
        (folder / "history.json").write_text("{", encoding="utf-8")
    else:
        document = json.loads((folder / "history.json").read_text("utf-8"))
        document["unexpected"] = 1
        (folder / "history.json").write_text(json.dumps(document), encoding="utf-8")


@pytest.mark.parametrize(
    "how", ["tiles-changed", "tiles-short", "tiles-missing", "json-broken", "json-extra"]
)
def test_a_damaged_map_is_an_error_not_an_empty_layer(
    copied: Path, how: str, caplog: pytest.LogCaptureFixture
) -> None:
    damage(copied, how)
    client = client_for(copied)

    with caplog.at_level(logging.ERROR, logger="chigis.histmap.result"):
        described = client.get(URL)
        tiles = client.get(TILES)

    assert (described.status_code, described.json()) == (503, UNAVAILABLE)
    assert (tiles.status_code, tiles.json()) == (503, UNAVAILABLE)
    assert [r.message for r in caplog.records].count(caplog.records[0].message) == 1


def test_a_running_server_sees_changed_and_removed_files(copied: Path) -> None:
    client = client_for(copied)
    assert client.get(URL).json()["available"] is True
    folder = copied / "histmap"
    content = bytearray((folder / "history.pmtiles").read_bytes())
    content[-1] ^= 1

    (folder / "history.pmtiles").write_bytes(bytes(content))
    assert client.get(URL).status_code == 503

    document = json.loads((folder / "history.json").read_text("utf-8"))
    document["tiles"]["sha256"] = hashlib.sha256(content).hexdigest()
    (folder / "history.json").write_text(json.dumps(document), encoding="utf-8")
    fixed = client.get(URL).json()
    assert fixed["map"]["tiles"]["url"].endswith(hashlib.sha256(content).hexdigest()[:12])
    assert client.get(TILES).content == bytes(content)

    (folder / "history.json").unlink()
    assert client.get(URL).json() == {"available": False, "map": None}


def test_openapi_describes_the_response(made: TestClient) -> None:
    schema = made.get("/api/openapi.json").json()

    operation = schema["paths"][URL]["get"]
    assert operation["tags"] == ["history-map"]
    assert "503" in operation["responses"]
    assert TILES not in schema["paths"]
    fields = schema["components"]["schemas"]["HistoryMapOut"]["properties"]
    assert list(fields) == list(EXAMPLE["map"])

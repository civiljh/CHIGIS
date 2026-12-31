"""타일 하나를 함께 갖는 결과(연도별 변화, 3D 지형)의 타일 주소. 결과 파일은 시험용 가짜다."""

import hashlib
import json
import logging
import os
from pathlib import Path

import pytest

from chigis.api.tiles import FILE_NOT_FOUND_MESSAGE
from chigis.results import ResultUnavailableError
from chigis.results_tiles import TiledResultStore
from chigis.timeline.result import TimelineDocument
from tests.api.support import client_for
from tests.support import error_envelope

SAMPLES = Path(__file__).parent / "extension_samples"
CONTENT = b"fake-tiles-bytes"
# 타일 주소는 `/api/v1/` 밖이라 오류 문장이 언어를 따르지 않는다.
KOREAN = {"timeline": "연도별 변화", "terrain": "3D 지형"}
each_feature = pytest.mark.parametrize("name", KOREAN)


def url(name: str) -> str:
    return f"/tiles/{name}.pmtiles"


def tile_file(data_dir: Path, name: str) -> Path:
    return data_dir / name / f"{name}.pmtiles"


def write_result(data_dir: Path, name: str, content: bytes = CONTENT) -> None:
    """타일 파일과, 그 크기·SHA-256을 적은 문서."""
    document = json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    document["tiles"] |= {
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }
    folder = data_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    tile_file(data_dir, name).write_bytes(content)
    (folder / f"{name}.json").write_text(json.dumps(document), encoding="utf-8")


def unavailable(name: str) -> dict[str, object]:
    message = (
        f"{KOREAN[name]} 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
        f"uv run python -m chigis.{name} 명령을 다시 실행하세요."
    )
    return error_envelope("data_not_ready", message)


def break_tiles(data_dir: Path, name: str, how: str) -> None:
    path = tile_file(data_dir, name)
    if how == "same-size":
        path.write_bytes(CONTENT.upper())
    elif how == "other-size":
        path.write_bytes(CONTENT + b"!")
    else:
        path.unlink()
        if how == "folder":
            path.mkdir()


def later(path: Path) -> None:
    """크기가 같은 파일을 곧바로 다시 쓰면 수정 시각까지 같을 수 있어, 실제 재생성처럼 뒤로 민다."""
    status = path.stat()
    os.utime(path, ns=(status.st_atime_ns, status.st_mtime_ns + 1_000_000_000))


@each_feature
def test_without_a_result_the_tiles_are_not_found(name: str, tmp_path: Path) -> None:
    client = client_for(tmp_path / "data")

    response = client.get(url(name))

    assert response.status_code == 404
    assert response.json() == error_envelope("not_found", FILE_NOT_FOUND_MESSAGE)


@each_feature
def test_tiles_without_their_document_are_not_served(name: str, tmp_path: Path) -> None:
    write_result(tmp_path, name)
    (tmp_path / name / f"{name}.json").unlink()

    assert client_for(tmp_path).get(url(name)).status_code == 404


@each_feature
def test_tiles_are_served_with_etag_and_ranges(name: str, tmp_path: Path) -> None:
    write_result(tmp_path, name)
    client = client_for(tmp_path)
    sha256 = hashlib.sha256(CONTENT).hexdigest()

    whole = client.get(url(name))
    pinned = client.get(url(name), params={"v": sha256[:12]})
    part = client.get(url(name), headers={"Range": "bytes=0-3"})
    same = client.get(url(name), headers={"If-None-Match": f'"{sha256}"'})

    assert (whole.status_code, whole.content) == (200, CONTENT)
    assert whole.headers["content-type"] == "application/vnd.pmtiles"
    assert whole.headers["etag"] == f'"{sha256}"'
    assert "immutable" not in whole.headers["cache-control"]
    assert "immutable" in pinned.headers["cache-control"]
    assert (part.status_code, part.content) == (206, CONTENT[:4])
    assert part.headers["content-range"] == f"bytes 0-3/{len(CONTENT)}"
    assert (same.status_code, same.content) == (304, b"")


@each_feature
@pytest.mark.parametrize("how", ["same-size", "other-size", "missing", "folder"])
def test_tiles_that_do_not_match_the_document_are_refused(
    name: str, how: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write_result(tmp_path, name)
    break_tiles(tmp_path, name, how)
    client = client_for(tmp_path)

    with caplog.at_level(logging.INFO):
        responses = [client.get(url(name)), client.get(url(name))]

    for response in responses:
        assert (response.status_code, response.json()) == (503, unavailable(name))
        assert str(tmp_path) not in response.text
    [message] = [r.getMessage() for r in caplog.records if r.name.startswith("chigis")]
    assert f"{name}.pmtiles" in message
    assert str(tmp_path) not in caplog.text
    # 문서는 멀쩡하므로 결과 주소는 그대로 답한다.
    assert client.get(f"/api/v1/{name}").json()["available"] is True


@each_feature
def test_a_broken_document_hides_the_tiles(name: str, tmp_path: Path) -> None:
    write_result(tmp_path, name)
    (tmp_path / name / f"{name}.json").write_text("{", encoding="utf-8")

    response = client_for(tmp_path).get(url(name))

    assert (response.status_code, response.json()) == (503, unavailable(name))


@each_feature
def test_a_running_server_sees_tiles_that_change(name: str, tmp_path: Path) -> None:
    client = client_for(tmp_path)
    seen = [client.get(url(name)).status_code]

    write_result(tmp_path, name)
    seen.append(client.get(url(name)).status_code)
    break_tiles(tmp_path, name, "other-size")
    seen.append(client.get(url(name)).status_code)
    write_result(tmp_path, name, b"rebuilt-tiles")
    later(tmp_path / name / f"{name}.json")
    rebuilt = client.get(url(name))
    seen.append(rebuilt.status_code)
    (tmp_path / name / f"{name}.json").unlink()
    seen.append(client.get(url(name)).status_code)

    assert seen == [404, 200, 503, 200, 404]
    assert rebuilt.content == b"rebuilt-tiles"


def test_a_tile_that_could_not_be_read_is_read_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """권한처럼 크기와 수정 시각이 그대로인 채 풀리는 원인은 기억하지 않는다."""
    write_result(tmp_path, "timeline")
    folder = tmp_path / "timeline"
    store = TiledResultStore(
        folder / "timeline.json", folder / "timeline.pmtiles", TimelineDocument, "시험"
    )
    read_bytes = Path.read_bytes

    def denied(path: Path) -> bytes:
        if path.suffix == ".pmtiles":
            raise PermissionError(13, "Permission denied", str(path))
        return read_bytes(path)

    with monkeypatch.context() as patch, caplog.at_level(logging.INFO):
        patch.setattr(Path, "read_bytes", denied)
        for _ in range(2):
            with pytest.raises(ResultUnavailableError, match="Permission denied"):
                store.tiles()
    tiles = store.tiles()

    assert tiles is not None
    assert tiles.content == CONTENT
    assert len(caplog.records) == 1
    assert str(tmp_path) not in caplog.text


@each_feature
def test_openapi_hides_the_tile_address(name: str, tmp_path: Path) -> None:
    paths = client_for(tmp_path / "data").get("/api/openapi.json").json()["paths"]

    assert url(name) not in paths

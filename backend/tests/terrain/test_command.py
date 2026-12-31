"""`python -m chigis.terrain`의 전체 실행(지어낸 표고)."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.catalog.manifest import MANIFEST_FILENAME
from chigis.catalog.store import raw_dir
from chigis.terrain import __main__ as terrain_main
from chigis.terrain.command import run_terrain, write_outputs
from chigis.terrain.errors import TerrainError
from chigis.terrain.render import decode_webp
from tests.api.support import client_for
from tests.histmap import reader
from tests.i18n.support import untranslated, use_synthetic_english
from tests.terrain import support

NOTES = [
    "이 높이는 땅만이 아니라 나무와 건물의 높이를 포함한 표면입니다. "
    "산림과 도심에서 실제 지면보다 높게 보입니다.",
    "자료가 덮지 않은 곳(경주시에서 약 5km 밖)은 0m로 평평하게 보입니다.",
]


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return support.make_data_dir(tmp_path / "data")


def silent(line: str) -> None:
    del line


def stored_heights(rgb: NDArray[np.uint8]) -> NDArray[np.float64]:
    """Terrarium 방식을 만드는 코드와 따로 푼다."""
    red, green, blue = (rgb[band].astype(np.float64) for band in range(3))
    return np.asarray(red * 256 + green + blue / 256 - 32768, dtype=np.float64)


def places(z: int, x: int, y: int) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """타일 화소 가운데의 경위도. 만드는 코드와 따로, 슬리피 맵의 표준 식으로 계산한다."""
    across = (x + (np.arange(256) + 0.5) / 256) / 2**z
    down = (y + (np.arange(256) + 0.5) / 256) / 2**z
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * down))))
    return across * 360 - 180, lat


def test_every_pixel_holds_the_height_of_its_place(data: Path) -> None:
    document, content = run_terrain(data, silent)
    west, south, east, north = document.coverage
    centres_lon, centres_lat = support.pixel_centres()
    found: list[NDArray[np.float64]] = []
    between = 0

    for (z, x, y), blob in reader.read(content).tiles.items():
        if z != 12:
            continue
        lon, lat = places(z, x, y)
        heights = stored_heights(decode_webp(blob))
        inside = (lat[:, None] >= south) & (lat[:, None] <= north) & (lon >= west) & (lon <= east)
        assert (heights[~inside] == 0).all()
        # 원본 화소 가운데들 사이에서는 지어낸 평면을 0.25m로 반올림한 값이다.
        middle = (lon >= centres_lon[0]) & (lon <= centres_lon[-1])
        middle = middle & (lat[:, None] <= centres_lat[0]) & (lat[:, None] >= centres_lat[-1])
        difference = np.abs(heights - support.plane(lon[None, :], lat[:, None]))
        assert difference[middle].max(initial=0.0) <= 0.125 + 1e-3
        between += int(middle.sum())
        found.append(heights[inside])

    assert between > 10_000
    values = np.concatenate(found)
    assert document.elevation_range_m == (values.min(), values.max())


def test_the_document_says_what_the_tiles_are(data: Path) -> None:
    document, content = run_terrain(data, silent)
    archive = reader.read(content)

    assert (document.encoding, document.tile_size, document.vertical_step_m) == (
        "terrarium",
        256,
        0.25,
    )
    assert document.coverage == pytest.approx((129.2, 35.84, 129.28, 35.9))
    source = document.source
    assert (source.dataset_id, source.title) == (support.DEM_ID, support.TITLE)
    assert source.attribution == support.ATTRIBUTION
    dem = raw_dir(data, support.DEM_ID) / "dem.tif"
    assert source.file_sha256 == hashlib.sha256(dem.read_bytes()).hexdigest()
    assert document.notes == NOTES
    tiles = document.tiles
    assert (tiles.size_bytes, tiles.sha256) == (len(content), hashlib.sha256(content).hexdigest())
    assert (tiles.min_zoom, tiles.max_zoom, tiles.count) == (8, 12, len(archive.tiles))
    assert tiles.bounds == document.coverage
    assert sorted({z for z, _, _ in archive.tiles}) == [8, 9, 10, 11, 12]
    header = archive.header
    assert (header["min_zoom"], header["max_zoom"], header["tile_type"]) == (8, 12, 4)


def test_the_same_source_gives_the_same_bytes(data: Path) -> None:
    first, first_content = run_terrain(data, silent)
    second, second_content = run_terrain(data, silent)

    assert first_content == second_content
    assert first.model_dump(exclude={"created_at"}) == second.model_dump(exclude={"created_at"})


def test_the_server_serves_what_was_written(data: Path) -> None:
    document, content = run_terrain(data, silent)
    folder = write_outputs(data, document, content)

    assert sorted(path.name for path in folder.iterdir()) == ["terrain.json", "terrain.pmtiles"]
    client = client_for(data)
    body = client.get("/api/v1/terrain").json()
    written = json.loads((folder / "terrain.json").read_text(encoding="utf-8"))
    assert body == {"available": True, "result": written}
    response = client.get("/tiles/terrain.pmtiles", params={"v": document.tiles.sha256[:12]})
    assert response.status_code == 200
    assert response.content == content


def test_the_notes_are_served_in_english(data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_outputs(data, *run_terrain(data, silent))
    use_synthetic_english(monkeypatch, [(support.TITLE, "Test elevation")])

    english = client_for(data).get("/api/v1/terrain", headers={"Accept-Language": "en"}).json()

    assert untranslated(english) == []
    result = english["result"]
    assert result["source"]["title"] == "Test elevation"
    assert result["notes"][0].startswith("These heights describe a surface")
    assert "about 5 km outside Gyeongju" in result["notes"][1]


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("no_manifest", "uv run chigis fetch --only cop_dem_glo30"),
        ("broken_manifest", "받은 기록을 읽을 수 없습니다"),
        ("changed_file", "받은 기록과 다릅니다"),
        ("no_file", "받은 기록과 다릅니다"),
        ("no_record", "cop_dem_glo30 항목이 없습니다"),
    ],
)
def test_data_that_is_missing_or_changed_is_refused(damage: str, message: str, data: Path) -> None:
    folder = raw_dir(data, support.DEM_ID)
    if damage == "no_manifest":
        (folder / MANIFEST_FILENAME).unlink()
    elif damage == "broken_manifest":
        (folder / MANIFEST_FILENAME).write_text("{", encoding="utf-8")
    elif damage == "changed_file":
        with (folder / "dem.tif").open("ab") as stream:
            stream.write(b"\0")
    elif damage == "no_file":
        (folder / "dem.tif").unlink()
    else:
        support.write_catalog(data, [])

    with pytest.raises(TerrainError, match=message):
        run_terrain(data, silent)
    assert not (data / "terrain").exists()


def test_the_command_reports_failures_in_korean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path / "empty"))

    assert terrain_main.main([]) == 1

    assert capsys.readouterr().err.startswith("오류: 받은 표고 자료가 없습니다.")
    assert not (tmp_path / "empty" / "terrain").exists()


def test_the_command_writes_the_tiles_and_says_so(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(data))

    assert terrain_main.main([]) == 0

    printed = capsys.readouterr()
    assert "3D 지형 타일을 만들었습니다" in printed.out
    assert printed.err == ""
    assert (data / "terrain" / "terrain.json").is_file()


def test_the_command_tells_when_the_tiles_are_large(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(data))
    monkeypatch.setattr(terrain_main, "SIZE_LIMIT_BYTES", 10)

    assert terrain_main.main([]) == 0

    assert "알림: 타일 파일이" in capsys.readouterr().err

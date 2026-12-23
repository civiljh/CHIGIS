"""`python -m chigis.histmap`: 가짜 도엽·경계·격자로 처음부터 끝까지."""

import json
import math
from pathlib import Path

import numpy as np
import pytest

from chigis.histmap import __main__ as command
from chigis.histmap.build import HistmapError, build_history_map
from chigis.histmap.fetch import image_name
from chigis.histmap.georef import wgs84_to_tokyo
from chigis.histmap.result import HistoryDocument, HistoryStore
from chigis.histmap.texts import ATTRIBUTION, DATASET_ID, NOTES, TITLE
from tests.histmap import reader
from tests.histmap.support import (
    CITY_EAST,
    CITY_NORTH,
    CITY_WEST,
    EAST,
    NORTH,
    RESERVOIR,
    SEA_WEST,
    SOUTH,
    WEST,
    WEST_SHEET,
    fake_atlas,
    grid_cells,
    jpeg_bytes,
    read_bands,
    write_world,
)

ZOOM = 14


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("histmap") / "data"
    write_world(data_dir)
    build_history_map(data_dir, fake_atlas(), quality=80)
    return data_dir


def outputs(data_dir: Path) -> tuple[bytes, bytes]:
    folder = data_dir / "histmap"
    return (folder / "history.pmtiles").read_bytes(), (folder / "history.json").read_bytes()


def pixel_of(archive: reader.Archive, lon: float, lat: float) -> tuple[int, int]:
    """WGS84 점의 (밝기, 불투명도). 타일이 없으면 (0, 0)."""
    scale = 2**ZOOM * 512
    x = (lon + 180) / 360 * scale
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * scale
    data = archive.tiles.get((ZOOM, int(x // 512), int(y // 512)))
    if data is None:
        return 0, 0
    column, row = int(x % 512), int(y % 512)
    bands = read_bands(data)
    alpha = int(bands[3, row, column]) if bands.shape[0] == 4 else 255
    return int(bands[0, row, column]), alpha


def test_the_two_files_agree_and_describe_the_map(built: Path) -> None:
    content, text = outputs(built)
    document = HistoryDocument.model_validate_json(text)
    archive = reader.read(content)

    assert document.title == TITLE
    assert (document.attribution, document.notes) == (ATTRIBUTION, NOTES)
    assert document.license == "Public Domain Mark 1.0"
    assert document.tiles.count == len(archive.tiles)
    assert (document.tiles.min_zoom, document.tiles.max_zoom, document.tiles.tile_size) == (
        9,
        14,
        512,
    )
    assert {z for z, _, _ in archive.tiles} == set(range(9, 15))
    assert [s.id for s in document.sheets] == ["aa000aa0001", "aa000aa0002"]
    assert document.sheets[0].source_url == "https://purl.stanford.edu/aa000aa0001"
    assert document.position_check.model_dump() == {"points": 2, "median_m": 30, "max_m": 30}
    manifest = json.loads((built / "raw" / DATASET_ID / "manifest.json").read_text("utf-8"))
    assert document.retrieved_at.isoformat().replace("+00:00", "Z") == manifest["retrieved_at"]
    loaded = HistoryStore(built).current()
    assert loaded is not None
    assert loaded.content == content
    west, south, east, north = document.tiles.bounds
    assert CITY_WEST < west < east < CITY_EAST + 0.0005
    assert south > 35.8030
    assert north < CITY_NORTH + 0.0005
    assert archive.header["min_lon_e7"] == round(west * 10_000_000)


def test_the_drawn_share_of_land_cells_is_computed(built: Path) -> None:
    document = HistoryDocument.model_validate_json(outputs(built)[1])

    # 상수가 아니라 계산한 값이다: 육지 격자 중심 가운데 두 도엽의 경위도 안에 드는 비율.
    land, _ = grid_cells()
    lon, lat = wgs84_to_tokyo(land["lon"], land["lat"])
    inside = (lon >= WEST) & (lon < EAST) & (lat >= SOUTH) & (lat < NORTH)
    assert document.land_covered_percent == round(float(inside.mean()) * 100, 1)
    assert 50 < document.land_covered_percent < 100


def test_land_water_and_sheets_are_cut_as_described(built: Path) -> None:
    archive = reader.read(outputs(built)[0])

    west_gray, west_alpha = pixel_of(archive, 129.2050, 35.8070)
    east_gray, east_alpha = pixel_of(archive, 129.2095, 35.8070)
    assert (west_alpha, east_alpha) == (255, 255)
    assert 95 <= west_gray <= 150
    assert 160 <= east_gray <= 215
    assert pixel_of(archive, *RESERVOIR)[1] == 255
    assert pixel_of(archive, SEA_WEST + 0.0008, 35.8070)[1] == 255  # 해안 150m
    assert pixel_of(archive, SEA_WEST + 0.0035, 35.8070)[1] == 0  # 바다
    assert pixel_of(archive, 129.1968, 35.8070)[1] == 0  # 도엽 밖
    assert pixel_of(archive, 129.2050, CITY_NORTH + 0.0006)[1] == 0  # 도엽 안, 시 밖


def test_a_second_build_makes_the_same_bytes(tmp_path: Path, built: Path) -> None:
    data_dir = tmp_path / "data"
    write_world(data_dir)
    build_history_map(data_dir, fake_atlas(), quality=80)
    first = outputs(data_dir)

    build_history_map(data_dir, fake_atlas(), quality=80)

    second = outputs(data_dir)
    assert second == first
    # retrieved_at은 원본 파일의 시각이라 다른 폴더와는 다를 수 있다. 타일은 같다.
    assert first[0] == outputs(built)[0]
    assert sorted(p.name for p in (data_dir / "histmap").iterdir()) == [
        "history.json",
        "history.pmtiles",
    ]


def test_a_position_that_differs_stops_and_keeps_the_previous_map(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_world(data_dir)
    build_history_map(data_dir, fake_atlas(), quality=80)
    before = outputs(data_dir)

    with pytest.raises(HistmapError, match="위치 확인 값이 다릅니다"):
        build_history_map(data_dir, fake_atlas(expected=32.0), quality=80)

    assert outputs(data_dir) == before


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("remove", "원본 지도가 없습니다"),
        ("replace", "수집 기록과 다릅니다"),
        ("manifest", "원본 지도가 없습니다"),
    ],
)
def test_missing_or_changed_originals_stop_the_build(
    tmp_path: Path, damage: str, message: str
) -> None:
    data_dir = tmp_path / "data"
    write_world(data_dir)
    folder = data_dir / "raw" / DATASET_ID
    target = folder / image_name(WEST_SHEET)
    if damage == "remove":
        target.unlink()
    elif damage == "replace":
        target.write_bytes(jpeg_bytes(np.full((260, 300), 7, dtype=np.uint8)))
    else:
        (folder / "manifest.json").unlink()

    with pytest.raises(HistmapError, match=message) as caught:
        build_history_map(data_dir, fake_atlas(), quality=80)

    assert f"chigis fetch --only {DATASET_ID}" in str(caught.value)
    assert not (data_dir / "histmap").exists()


def test_missing_grid_or_boundary_asks_for_the_analysis_build(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_world(data_dir)
    (data_dir / "build" / "excluded_cells.parquet").unlink()

    with pytest.raises(HistmapError, match="uv run chigis build"):
        build_history_map(data_dir, fake_atlas(), quality=80)


def test_the_command_reports_and_exits_1_without_originals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path / "data"))

    assert command.main([]) == 1

    error = capsys.readouterr().err
    assert "원본 지도가 없습니다" in error
    assert f"uv run chigis fetch --only {DATASET_ID}" in error

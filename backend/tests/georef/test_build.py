"""`python -m chigis.georef`: 가짜 도엽·표고·경계로 처음부터 끝까지."""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from chigis.api import georef as georef_api
from chigis.georef import __main__ as command
from chigis.georef import corners
from chigis.georef.build import GeorefError, build_georef
from chigis.georef.result import GeorefDocument, GeorefStore
from chigis.georef.summary import summary_lines
from chigis.histmap.build import HistmapError
from tests.api.support import client_for
from tests.georef.parity import assert_fit_gives_the_table_of
from tests.georef.support import SMALL
from tests.georef.world import (
    SHIFT_M,
    TRUE_SHIFT,
    world_sheets,
    world_summits,
    write_world,
)
from tests.histmap import reader

SHEETS = world_sheets()
SHEET_OF = {sheet.sheet_id: sheet for sheet in SHEETS}


def build(data_dir: Path) -> GeorefDocument:
    return build_georef(
        data_dir,
        sheets=SHEETS,
        summits=world_summits(SHEETS),
        settings=SMALL,
        quality=80,
    )


def outputs(data_dir: Path) -> tuple[bytes, bytes]:
    folder = data_dir / "georef"
    return (folder / "georef.pmtiles").read_bytes(), (folder / "georef.json").read_bytes()


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("georef") / "data"
    write_world(data_dir)
    return data_dir


@pytest.fixture(scope="module")
def document(world: Path) -> GeorefDocument:
    return build(world)


@pytest.fixture
def copy(world: Path, document: GeorefDocument, tmp_path: Path) -> Path:
    """결과까지 있는 자료 폴더의 복사본. 망가뜨려도 된다."""
    target = tmp_path / "data"
    shutil.copytree(world, target)
    return target


def test_the_automatic_points_recover_the_shift(document: GeorefDocument) -> None:
    used = [point for point in document.points if point.used]

    assert len(used) >= 0.6 * len(document.points)
    errors = []
    for point in used:
        sheet = SHEET_OF[point.sheet]
        true_pixel = np.array([point.pixel]) + TRUE_SHIFT
        expected = corners.to_ground(sheet, true_pixel)[0]
        found = corners.ground_of_lonlat(np.array([point.target]))[0]
        errors.append(np.linalg.norm(found - expected))
    assert np.median(errors) < 3
    assert [sheet.used for sheet in document.sheets] == [
        sum(1 for point in used if point.sheet == sheet.id) for sheet in document.sheets
    ]


def test_the_trial_is_better_than_the_current_method(document: GeorefDocument) -> None:
    overall = {t.id: t.overall for t in document.transforms}
    trial = overall[document.trial.transform]

    assert document.trial.transform != "corners"
    assert trial is not None
    assert overall["corners"] is not None
    assert trial.median_m < 0.3 * overall["corners"].median_m
    assert overall["corners"].median_m == pytest.approx(SHIFT_M, abs=2)
    assert document.verification.better
    assert "정확하다고 말할 수 있습니다" in document.verification.statement
    assert document.verification.clear.points == 10
    assert document.verification.all.points == 12
    for summit in document.summits:
        assert summit.now_m == pytest.approx(SHIFT_M, abs=1)
        assert summit.trial_m < 0.3 * summit.now_m


def test_the_points_and_the_map_are_described(document: GeorefDocument) -> None:
    # 가짜 자료는 블록마다 학습 점이 충분해 쓰는 점은 모두 잰다. 버린 점은 재지 않는다.
    for point in document.points:
        assert (point.residual is not None) == point.used
    assert [sheet.id for sheet in document.sheets] == [s.sheet_id for s in SHEETS]
    cells = document.error_map.cells
    assert cells
    assert any(cell.now_m is not None for cell in cells)
    assert all((cell.now_m is None) == (cell.trial_m is None) for cell in cells)
    assert [point.id[:1] for point in document.points] == sorted(
        point.id[:1] for point in document.points
    )


def test_the_two_files_agree(world: Path, document: GeorefDocument) -> None:
    content, text = outputs(world)
    archive = reader.read(content)

    assert GeorefDocument.model_validate_json(text) == document
    assert document.tiles.count == len(archive.tiles)
    assert {z for z, _, _ in archive.tiles} == set(range(9, 15))
    store = GeorefStore(world)
    tiles = store.tiles()
    assert tiles is not None
    assert tiles.content == content
    assert tiles.sha256 == document.tiles.sha256


def test_a_second_build_makes_the_same_bytes_without_server_paths(copy: Path, world: Path) -> None:
    first = outputs(copy)

    build(copy)

    assert outputs(copy) == first == outputs(world)
    assert sorted(p.name for p in (copy / "georef").iterdir()) == ["georef.json", "georef.pmtiles"]
    for content in first:
        assert str(copy.parent).encode() not in content
        assert str(world.parent).encode() not in content


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("raw/cop_dem_glo30/dem.tif", "표고 자료가 없습니다"),
        ("raw/cop_dem_glo30/manifest.json", "표고 자료가 없습니다"),
        ("raw/stanford_topo50k_1936/manifest.json", "원본 지도가 없습니다"),
        ("build/features.json", "시 경계와 분석 격자가 필요합니다"),
    ],
)
def test_a_missing_input_stops_and_keeps_the_previous_result(
    copy: Path, damage: str, message: str
) -> None:
    before = outputs(copy)
    (copy / damage).unlink()

    with pytest.raises((GeorefError, HistmapError), match=message):
        build(copy)

    assert outputs(copy) == before


def test_an_altered_elevation_file_is_refused(copy: Path) -> None:
    with (copy / "raw" / "cop_dem_glo30" / "dem.tif").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(GeorefError, match="수집 기록과 다릅니다"):
        build(copy)


def test_a_result_that_cannot_be_checked_is_not_written(copy: Path) -> None:
    no_clear = tuple(replace(summit, clear=False) for summit in world_summits(SHEETS))
    before = outputs(copy)

    with pytest.raises(GeorefError, match="확인 지점이 없습니다"):
        build_georef(copy, sheets=SHEETS, summits=no_clear, settings=SMALL, quality=80)

    assert outputs(copy) == before


def test_sending_the_automatic_points_back_gives_the_table_of_the_document(
    world: Path, document: GeorefDocument, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(georef_api, "_SHEETS_BY_ID", SHEET_OF)
    monkeypatch.setattr(georef_api, "SETTINGS", SMALL)

    assert_fit_gives_the_table_of(client_for(world), document)


def test_the_summary_is_korean_and_has_no_server_path(
    document: GeorefDocument, world: Path
) -> None:
    lines = "\n".join(summary_lines(document))

    assert "시험1" in lines
    assert "판정: " in lines
    assert "타일" in lines
    assert str(world.parent) not in lines
    json.loads(document.model_dump_json())


def test_the_command_says_what_to_do_when_inputs_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path / "empty"))

    assert command.main([]) == 1

    message = capsys.readouterr().err
    assert message.startswith("오류: ")
    assert "원본 지도가 없습니다" in message
    assert "이전에 만든 파일이 있으면 그대로 둡니다" in message
    assert str(tmp_path) not in message

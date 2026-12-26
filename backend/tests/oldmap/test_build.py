"""`build_oldmap`을 처음부터 끝까지. 원본 지도 없이 가짜 도엽과 손으로 정한 신경망을 쓴다."""

import os
import shutil
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pyogrio
import pytest
import shapely

from chigis.histmap.build import HistmapError
from chigis.oldmap import build
from chigis.oldmap.__main__ import main
from chigis.oldmap.errors import OldmapError
from chigis.oldmap.result import (
    DOCUMENT_NAME,
    LAND_TILES_NAME,
    SYMBOL_TILES_NAME,
    OldmapDocument,
    OldmapStore,
)
from chigis.oldmap.tiles import land_tiles
from tests.oldmap.support import (
    SETTINGS,
    World,
    city_in_lonlat,
    dots_in_city,
    everything_shown,
    write_world,
)

NOW = datetime(2026, 1, 2, 3, 4, 5, 6, tzinfo=UTC)
FILES = (DOCUMENT_NAME, LAND_TILES_NAME, SYMBOL_TILES_NAME)

Built = tuple[World, OldmapDocument]


def _build(world: World, data_dir: Path, jobs: int = 1) -> OldmapDocument:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(build, "decide", everything_shown)
        return build.build_oldmap(
            data_dir,
            sheets=world.sheets,
            assets=world.assets,
            settings=SETTINGS,
            jobs=jobs,
            now=NOW,
        )


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Built:
    world = write_world(tmp_path_factory.mktemp("oldmap") / "data")
    before = dict(os.environ)
    document = _build(world, world.data_dir)
    assert dict(os.environ) == before  # 작업 프로세스에 줄 환경 변수는 되돌린다
    return world, document


def _copy(world: World, target: Path, *skip: str) -> Path:
    shutil.copytree(world.data_dir, target, ignore=shutil.ignore_patterns(*skip))
    return target


def test_only_symbols_inside_the_frame_and_the_city_are_counted(built: Built) -> None:
    world, document = built

    paddy, *others = document.symbols

    assert paddy.count == dots_in_city(world.sheets) > 20
    assert paddy.shown
    assert [s.count for s in others] == [0] * 5


def test_the_symbol_tiles_hold_the_counted_points(built: Built) -> None:
    world, document = built
    path = world.data_dir / "oldmap" / SYMBOL_TILES_NAME

    frame = pyogrio.read_dataframe(path, layer="symbols", ZOOM_LEVEL=14)

    xy, owner = shapely.get_coordinates(np.asarray(frame.geometry.array), return_index=True)
    _, first = np.unique(np.round(xy / 20), axis=0, return_index=True)  # 타일 둘레의 겹침
    assert len(first) == document.symbols[0].count
    lonlat = shapely.get_coordinates(np.asarray(frame.to_crs("EPSG:4326").geometry.array))
    assert city_in_lonlat(world.sheets, lonlat).all()
    assert set(frame["k"].to_numpy()[owner]) == {0}


def test_every_cell_with_the_old_map_is_counted_and_tiled(built: Built) -> None:
    world, document = built
    path = world.data_dir / "oldmap" / LAND_TILES_NAME

    frame = pyogrio.read_dataframe(path, layer="land", ZOOM_LEVEL=9)

    assert sum(c.cells for c in document.classes) == world.cells == len(frame)
    assert sum(c.cells for c in document.changes) <= world.cells
    assert (frame.loc[frame["l"] < 3, "c"].isna()).all()
    assert (document.land_tiles.min_zoom, document.land_tiles.max_zoom) == (9, 14)


def test_the_files_agree_with_each_other(built: Built) -> None:
    world, document = built
    folder = world.data_dir / "oldmap"
    store = OldmapStore(world.data_dir)

    assert sorted(p.name for p in folder.iterdir()) == sorted(FILES)
    assert store.current() == document
    assert store.tiles(LAND_TILES_NAME) is not None
    assert store.tiles(SYMBOL_TILES_NAME) is not None
    assert document.created_at == NOW.replace(microsecond=0)
    assert document.attribution == tuple(f"시험 출처 {i}" for i in build.SOURCE_IDS)
    assert document.labels.random_cells == 80
    assert document.test.unread == 4


def test_tiles_are_made_outside_the_data_folder(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GDAL의 임시 SQLite가 데이터 드라이브에 생기면 느린 드라이브에서 몇 배로 걸린다."""
    world, _ = built
    again = _copy(world, tmp_path / "data", "oldmap")
    folders: list[Path] = []

    def recording(folder: Path, *args: Any) -> Any:
        folders.append(folder)
        return land_tiles(folder, *args)

    monkeypatch.setattr(build, "land_tiles", recording)

    _build(world, again)

    assert len(folders) == 1
    assert not folders[0].is_relative_to(again)
    assert not folders[0].exists()
    assert sorted(p.name for p in (again / "oldmap").iterdir()) == sorted(FILES)


def test_the_number_of_jobs_does_not_change_a_byte(built: Built, tmp_path: Path) -> None:
    world, _ = built
    again = _copy(world, tmp_path / "data", "oldmap")

    _build(world, again, jobs=2)

    for name in FILES:
        assert (again / "oldmap" / name).read_bytes() == (
            world.data_dir / "oldmap" / name
        ).read_bytes(), name


def test_a_result_the_rules_would_hide_is_not_written(built: Built, tmp_path: Path) -> None:
    world, _ = built
    again = _copy(world, tmp_path / "data")
    before = {name: (again / "oldmap" / name).read_bytes() for name in FILES}

    with pytest.raises(OldmapError, match="만들지 않았습니다"):
        build.build_oldmap(again, sheets=world.sheets, assets=world.assets, settings=SETTINGS)

    assert {name: (again / "oldmap" / name).read_bytes() for name in FILES} == before


def test_without_the_position_fit_the_command_to_run_is_named(built: Built, tmp_path: Path) -> None:
    world, _ = built
    data_dir = _copy(world, tmp_path / "data", "oldmap", "georef")

    with pytest.raises(OldmapError, match=r"chigis\.georef"):
        _build(world, data_dir)


def test_labels_of_another_grid_are_refused(built: Built, tmp_path: Path) -> None:
    world, _ = built
    labels = world.assets.labels
    other = replace(labels.test_cells[0], cell_id="E0N0")
    assets = replace(
        world.assets, labels=replace(labels, test_cells=(other, *labels.test_cells[1:]))
    )

    with pytest.raises(OldmapError, match="분석 격자에 없습니다"):
        build.build_oldmap(world.data_dir, sheets=world.sheets, assets=assets, settings=SETTINGS)


def test_without_originals_nothing_is_read(built: Built, tmp_path: Path) -> None:
    world, _ = built

    with pytest.raises(HistmapError, match="원본 지도가 없습니다"):
        _build(world, tmp_path / "empty")


def test_the_command_says_what_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(tmp_path))

    assert main([]) == 1

    assert "원본 지도가 없습니다" in capsys.readouterr().err
    assert not (tmp_path / "oldmap").exists()


@pytest.mark.parametrize("jobs", ["0", "-1", "two"])
def test_the_command_needs_at_least_one_job(jobs: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--jobs", jobs])

    assert stopped.value.code == 2
    assert "1 이상의 정수" in capsys.readouterr().err

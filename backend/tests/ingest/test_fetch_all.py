"""`chigis fetch` 한 번으로 선택 항목이 아닌 여덟 데이터셋을 모두 준비한다.

국가유산청은 가짜 서버, OSM·주소 찾기 자료는 시험용 스냅샷, 표고·토지피복은 시험용 타일을 쓴다.
"""

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis import cli
from chigis.catalog.status import dataset_statuses
from chigis.cli import main
from chigis.config import REPO_ROOT
from chigis.geo.grid import GridExtent, GridSpec
from chigis.geo.rasters import read_elevation, read_landcover
from chigis.geo.vectors import read_boundary, read_waterways
from chigis.ingest import raster_datasets
from chigis.ingest.http import PoliteClient
from chigis.ingest.osm_model import OsmData
from chigis.ingest.osm_overpass import parse_boundary, parse_waterways
from chigis.ingest.osm_snapshot import snapshot_folder, write_snapshot
from tests.address.support import write_snapshots as write_address_snapshots
from tests.data_support import FIXED_NOW, Rig, build_world, make_client, make_rig
from tests.ingest import osm_support as support
from tests.ingest.raster_support import quadrant_tiles

DATASETS = [
    "khs_designated_boundary",
    "khs_heritage_attributes",
    "osm_gyeongju",
    "cop_dem_glo30",
    "esa_worldcover_2021",
    "juso_addresses",
    "sbiz_building_points",
    "osm_roads",
]
# 시험용 경계(129.02~129.42 × 35.65~36.0) ± 0.05°를 덮는 거친 타일
WEST, NORTH, SPAN_LON, SPAN_LAT = 128.95, 36.08, 0.55, 0.51
DEM_STEP, LANDCOVER_STEP = 1 / 600, 1 / 1200


def elevation_at(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> Any:
    return 40.0 + (rows % 7) + (cols % 5) * 0.5


def landcover_at(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> Any:
    return np.where((rows // 40 + cols // 40) % 4 == 0, 80, 10)


def make_tiles(folder: Path, *, step: float, shift: float, values: Any, dtype: str) -> list[str]:
    cols, rows = round(SPAN_LON / step), round(SPAN_LAT / step)
    return quadrant_tiles(
        folder,
        origin=(WEST - shift, NORTH + shift),
        step=step,
        cols=cols,
        rows=rows,
        split_col=cols // 2,
        split_row=rows // 2,
        values=values,
        dtype=dtype,
    )


@dataclass
class World:
    rig: Rig
    made: list[PoliteClient]

    def client(self) -> PoliteClient:
        client = make_client(self.rig.server, self.rig.clock)
        self.made.append(client)
        return client

    @property
    def data_dir(self) -> Path:
        return self.rig.data_dir


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    rig = make_rig(tmp_path, build_world())
    made = World(rig, [])
    write_snapshot(
        snapshot_folder(rig.data_dir),
        OsmData(
            parse_boundary(support.boundary_response(), support.BOUNDARY_QUERY, FIXED_NOW),
            parse_waterways(support.waterways_response(), support.WATERWAYS_QUERY, FIXED_NOW),
        ),
    )
    write_address_snapshots(rig.data_dir)
    dem = make_tiles(
        tmp_path / "dem",
        step=DEM_STEP,
        shift=DEM_STEP / 2,
        values=elevation_at,
        dtype="float32",
    )
    landcover = make_tiles(
        tmp_path / "wc", step=LANDCOVER_STEP, shift=0.0, values=landcover_at, dtype="uint8"
    )
    monkeypatch.setattr(raster_datasets, "dem_tiles", lambda: tuple(dem))
    monkeypatch.setattr(raster_datasets, "landcover_tiles", lambda: tuple(landcover))
    monkeypatch.setattr(raster_datasets, "DEM_STEP", DEM_STEP)
    monkeypatch.setattr(raster_datasets, "LANDCOVER_STEP", LANDCOVER_STEP)
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(rig.data_dir))
    monkeypatch.setattr(cli, "CLIENT_FACTORY", made.client)
    yield made
    rig.close()
    for client in made.made:
        client.close()


def test_one_command_prepares_every_default_dataset_and_a_second_one_sends_nothing(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["fetch"]) == 0

    first = capsys.readouterr()
    for dataset_id in DATASETS:
        assert f"- {dataset_id}: " in first.out
    assert "- osm_gyeongju: 저장된 원본으로 다시 만듦(요청 없음), 1006건" in first.out
    assert "- cop_dem_glo30: 서버에서 받음" in first.out
    # 국가유산청 5건과 표고·토지피복 2건. OSM·주소 찾기 자료는 스냅샷이라 세지 않는다.
    assert "요청 5건, 새로 저장한 파일 7건." in first.out
    assert first.err == ""
    assert len(world.rig.server.seen) == 5

    assert main(["fetch"]) == 0

    second = capsys.readouterr()
    assert second.out.count("이미 받아 둠(요청 없음)") == 8
    assert "요청 0건, 새로 저장한 파일 0건." in second.out
    assert second.err == ""
    assert len(world.rig.server.seen) == 5


def test_the_grid_build_can_read_what_was_prepared(world: World) -> None:
    assert main(["fetch"]) == 0

    raw = world.data_dir / "raw"
    boundary = read_boundary(raw / "osm_gyeongju" / "boundary.gpkg")
    waterways = read_waterways(raw / "osm_gyeongju" / "waterways.gpkg")
    assert boundary.area > 1.3e9
    assert len(waterways.river) > 0
    west, south, _east, _north = boundary.bounds
    extent = GridExtent.covering(GridSpec(), (west, south, west + 2_000, south + 2_000))
    elevation = read_elevation(raw / "cop_dem_glo30" / "dem.tif", extent)
    codes = read_landcover(raw / "esa_worldcover_2021" / "landcover.tif", extent)
    assert np.isfinite(elevation).all()
    assert set(np.unique(codes)) <= {10, 80}


def test_the_listing_shows_every_default_dataset_as_fetched_without_quality_failures(
    world: World,
) -> None:
    shutil.copytree(REPO_ROOT / "data" / "catalog", world.data_dir / "catalog")

    assert main(["fetch"]) == 0

    statuses = dataset_statuses(world.data_dir)
    # 과거 지도, 위성 임베딩, 뒤 기능의 네 자료는 선택 항목이라 기본 수집에서 받지 않는다.
    optional = [
        "stanford_topo50k_1936",
        "aef_embeddings_2021",
        "dlr_wsf_evolution",
        "khs_heritage_descriptions",
        "khs_alteration_criteria",
        "literature_papers",
    ]
    assert [status.dataset_id for status in statuses] == [*DATASETS, *optional]
    fetched = [status for status in statuses if status.dataset_id in DATASETS]
    assert {status.fetched for status in fetched} == {True}
    assert [status.fetched for status in statuses if status not in fetched] == [False] * 6
    assert [status.problem for status in statuses] == [None] * 14
    assert all(status.quality and status.quality.summary["fail"] == 0 for status in fetched)

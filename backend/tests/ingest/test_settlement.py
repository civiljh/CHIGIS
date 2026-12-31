"""`dlr_wsf_evolution` 수집. 타일은 작은 시험용 파일이며 실제 시가지 자료가 아니다."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
import rasterio
from numpy.typing import NDArray
from rasterio.transform import Affine
from shapely.geometry import box

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.catalog.quality import QualityCheck
from chigis.catalog.quality_settlement import run_settlement_checks
from chigis.catalog.store import catalog_path, load_catalog
from chigis.config import REPO_ROOT
from chigis.ingest import settlement
from chigis.ingest.context import FetchContext
from chigis.ingest.errors import InvalidDownloadError, PrerequisiteError, QualityFailedError
from chigis.ingest.http import PoliteClient
from chigis.ingest.settlement import SETTLEMENT_ID, fetch_settlement
from tests.data_support import FIXED_NOW, FakeClock, RecordingReporter
from tests.i18n.test_producers import assert_checks_translate
from tests.ingest.raster_support import write_tile
from tests.ingest.test_raster_datasets import BOUNDARY, write_boundary

STEP = settlement.WSF_STEP
# 시험용 격자: 경계 ±0.05°를 덮는다. 남쪽 타일을 먼저 적고, 두 타일은 40행이 겹친다.
WEST, NORTH = 129.14, 35.91
COLS, ROWS = 600, 560
NORTH_ROWS = (0, 320)
SOUTH_ROWS = (280, ROWS)


def years(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> NDArray[np.int32]:
    """4열마다 자료 없음(0), 나머지는 1985–2015년."""
    values = 1985 + (rows + cols) % 31
    return np.where(cols % 4 == 0, 0, values).astype(np.int32)


def tile(path: Path, rows: tuple[int, int], values: Any = years, step: float = STEP) -> str:
    grid_rows, grid_cols = np.meshgrid(np.arange(*rows), np.arange(COLS), indexing="ij")
    return write_tile(
        path, west=WEST, north=NORTH - rows[0] * step, step=step, data=values(grid_rows, grid_cols)
    )


@dataclass
class SettlementRig:
    data_dir: Path
    folder: Path
    tiles: list[str]
    reporter: RecordingReporter = field(default_factory=RecordingReporter)
    clients: list[PoliteClient] = field(default_factory=list)

    def new_run(self, *, force: bool = False) -> FetchContext:
        def nobody(request: httpx.Request) -> httpx.Response:
            raise AssertionError(f"래스터 수집이 httpx로 요청했습니다: {request.url}")

        clock = FakeClock()
        client = PoliteClient(
            transport=httpx.MockTransport(nobody),
            clock=clock.monotonic,
            sleep=clock.sleep,
            now=lambda: FIXED_NOW,
        )
        self.clients.append(client)
        return FetchContext(
            data_dir=self.data_dir,
            client=client,
            reporter=self.reporter,
            tool_version="0.0-test",
            force=force,
        )

    def output(self) -> Path:
        return self.data_dir / "raw" / SETTLEMENT_ID / "settlement.tif"

    def manifest(self) -> Manifest:
        manifest = read_manifest(self.data_dir / "raw" / SETTLEMENT_ID / MANIFEST_FILENAME)
        assert manifest is not None
        return manifest


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[SettlementRig]:
    folder = tmp_path / "tiles"
    tiles = [tile(folder / "south.tif", SOUTH_ROWS), tile(folder / "north.tif", NORTH_ROWS)]
    monkeypatch.setattr(settlement, "wsf_tiles", lambda: tuple(tiles))
    write_boundary(tmp_path / "data", BOUNDARY)
    made = SettlementRig(tmp_path / "data", folder, tiles)
    yield made
    for client in made.clients:
        client.close()


def expected_window(dataset: Any) -> NDArray[np.int32]:
    """결과 격자에 해당하는 전체 격자의 값."""
    col0 = round((dataset.transform.c - WEST) / STEP)
    row0 = round((NORTH - dataset.transform.f) / STEP)
    rows, cols = np.meshgrid(
        np.arange(row0, row0 + dataset.height),
        np.arange(col0, col0 + dataset.width),
        indexing="ij",
    )
    return years(rows, cols)


def test_fetch_keeps_the_original_pixels_of_the_two_tiles(rig: SettlementRig) -> None:
    outcome = fetch_settlement(rig.new_run())

    assert outcome.state == "fetched"
    with rasterio.open(rig.output()) as dataset:
        assert dataset.crs.to_epsg() == 4326
        assert dataset.dtypes == ("int32",)
        assert dataset.nodata is None
        assert dataset.transform.a == pytest.approx(STEP, rel=1e-12)
        data = dataset.read(1)
        assert np.array_equal(data, expected_window(dataset))
        # 경계 ±0.05°를 모두 덮는다.
        west, south, east, north = dataset.bounds
        assert (west, south) <= (129.15, 35.77)
        assert (east, north) >= (129.29, 35.90)
    manifest = rig.manifest()
    assert manifest.record_count == data.size == outcome.record_count
    assert manifest.counts == {"pixels": data.size}
    assert [check.check_id for check in manifest.quality] == [
        "values",
        "coverage",
        "overlap",
        "built_up_inside",
    ]
    assert {check.status for check in manifest.quality} == {"pass"}
    assert manifest.details["tiles"] == rig.tiles
    assert manifest.details["license"] == "CC BY 4.0"
    assert not changed_files(manifest, rig.output().parent)
    assert_checks_translate(manifest.quality)


def test_a_second_run_reads_nothing(rig: SettlementRig) -> None:
    fetch_settlement(rig.new_run())
    before = rig.output().stat()

    outcome = fetch_settlement(rig.new_run())

    assert outcome.state == "skipped"
    assert rig.output().stat().st_mtime_ns == before.st_mtime_ns


def test_overlapping_pixels_keep_the_first_tile_and_are_counted(rig: SettlementRig) -> None:
    def later(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> NDArray[np.int32]:
        # 겹치는 행(280–319)의 한 열에서만 남쪽 타일과 다른 값이다.
        values = years(rows, cols)
        return np.where((cols == 301) & (rows >= SOUTH_ROWS[0]), 2015 - values % 2, values)

    tile(rig.folder / "north.tif", NORTH_ROWS, later)

    fetch_settlement(rig.new_run())

    with rasterio.open(rig.output()) as dataset:
        assert np.array_equal(dataset.read(1), expected_window(dataset))  # 먼저 적은 타일의 값
    overlap = rig.manifest().quality[2]
    assert (overlap.check_id, overlap.status) == ("overlap", "warn")
    rows = np.arange(SOUTH_ROWS[0], NORTH_ROWS[1])
    cols = np.full(rows.shape, 301)
    original = years(rows, cols)
    differing = int((original != 2015 - original % 2).sum())
    assert overlap.value == differing > 0
    assert overlap.message.startswith(f"타일이 겹치는 화소 {differing}개의 값이 다릅니다.")
    assert_checks_translate(rig.manifest().quality)


def fails(rig: SettlementRig, check_id: str) -> QualityCheck:
    with pytest.raises(QualityFailedError) as failure:
        fetch_settlement(rig.new_run())
    assert not rig.output().exists()
    checks = {check.check_id: check for check in failure.value.checks}
    assert checks[check_id].status == "fail"
    assert_checks_translate(failure.value.checks)
    return checks[check_id]


def test_a_value_that_is_not_a_year_fails(rig: SettlementRig) -> None:
    def odd(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> NDArray[np.int32]:
        values = years(rows, cols)
        values[cols == 301] = 1984
        return values

    tile(rig.folder / "south.tif", SOUTH_ROWS, odd)

    check = fails(rig, "values")
    assert [item.split(" ×")[0] for item in check.items] == ["1984"]


def test_an_extent_the_tiles_do_not_cover_fails(
    rig: SettlementRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settlement, "wsf_tiles", lambda: (rig.tiles[0],))  # 남쪽 타일만

    fails(rig, "coverage")


def test_no_built_up_pixel_inside_the_city_fails(rig: SettlementRig) -> None:
    def empty_inside(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> NDArray[np.int32]:
        lon = WEST + (cols + 0.5) * STEP
        lat = NORTH - (rows + 0.5) * STEP
        west, south, east, north = BOUNDARY
        inside = (lon > west - 0.001) & (lon < east + 0.001)
        inside &= (lat > south - 0.001) & (lat < north + 0.001)
        return np.where(inside, 0, years(rows, cols)).astype(np.int32)

    tile(rig.folder / "south.tif", SOUTH_ROWS, empty_inside)
    tile(rig.folder / "north.tif", NORTH_ROWS, empty_inside)

    check = fails(rig, "built_up_inside")
    assert (check.value, check.message) == (0, "경주시 경계 안에 시가지 화소가 없습니다.")


def test_a_tile_with_another_pixel_size_is_refused(rig: SettlementRig) -> None:
    tile(rig.folder / "south.tif", SOUTH_ROWS, step=STEP * 1.001)

    with pytest.raises(InvalidDownloadError, match="해상도가 기대"):
        fetch_settlement(rig.new_run())

    assert not rig.output().exists()


def test_the_city_boundary_is_required_first(rig: SettlementRig) -> None:
    (rig.data_dir / "raw" / "osm_gyeongju" / "boundary.gpkg").unlink()

    with pytest.raises(PrerequisiteError, match="chigis fetch --only osm_gyeongju"):
        fetch_settlement(rig.new_run())


def test_the_messages_of_a_failed_check_have_english() -> None:
    data = np.array([[0, 1984, 2016, 2000]], dtype=np.int32)
    checks = run_settlement_checks(
        data,
        np.array([[True, True, False, True]]),
        Affine(1.0, 0.0, 0.0, 0.0, -1.0, 1.0),
        requested=(0.0, 0.0, 4.0, 1.0),
        conflicts=1_234,
        boundary=box(10.0, 10.0, 11.0, 11.0),  # 자료 밖이라 시가지 화소가 없다
    )

    assert [check.status for check in checks] == ["fail", "fail", "warn", "fail"]
    assert_checks_translate(checks)


def test_the_catalog_records_the_same_attribution_as_the_collector() -> None:
    records = {r.dataset_id: r for r in load_catalog(catalog_path(REPO_ROOT / "data"))}

    assert records[SETTLEMENT_ID].attribution == [settlement.ATTRIBUTION]

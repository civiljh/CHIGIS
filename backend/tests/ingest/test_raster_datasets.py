"""`cop_dem_glo30`·`esa_worldcover_2021` 수집. 타일은 작은 시험용 파일이며 실제 지형이 아니다."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import numpy as np
import pytest
import rasterio
import rasterio.errors
import shapely
from numpy.typing import NDArray
from shapely.geometry import MultiPolygon, box

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.geo.crs import lonlat_to_analysis_array
from chigis.ingest import raster_datasets, runner
from chigis.ingest.context import FetchContext
from chigis.ingest.errors import PrerequisiteError, QualityFailedError, SourceRefusedError
from chigis.ingest.http import PoliteClient
from chigis.ingest.raster_datasets import DEM_ID, LANDCOVER_ID, fetch_dem, fetch_landcover
from chigis.ingest.registry import IngestSpec
from tests.data_support import FIXED_NOW, FakeClock, RecordingReporter
from tests.ingest.raster_support import DEM_STEP, LANDCOVER_STEP, quadrant_tiles

# 첨성대(129.21903, 35.83470)를 품은 작은 가짜 경계
BOUNDARY = (129.20, 35.82, 129.24, 35.85)
# 타일이 덮는 범위. 경계 ±0.05°(129.15~129.29 × 35.77~35.90)보다 넓다.
TILE_WEST, TILE_NORTH = 129.14, 35.91
TILE_SPAN_LON, TILE_SPAN_LAT = 0.16, 0.15
DEM_ORIGIN = (TILE_WEST - DEM_STEP / 2, TILE_NORTH + DEM_STEP / 2)  # 반 화소 어긋난 원본 격자
DEM_SIZE = (round(TILE_SPAN_LON / DEM_STEP), round(TILE_SPAN_LAT / DEM_STEP))  # (열, 행)
LANDCOVER_SIZE = (round(TILE_SPAN_LON / LANDCOVER_STEP), round(TILE_SPAN_LAT / LANDCOVER_STEP))


def elevation_at(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> Any:
    return 40.0 + (rows % 7) + (cols % 5) * 0.5


def landcover_at(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> Any:
    codes = np.full(rows.shape, 10, dtype=np.uint8)
    codes[(rows // 100) % 3 == 1] = 50
    codes[(rows // 100) % 3 == 2] = 80
    codes[cols < 3] = 0
    return codes


def make_tiles(
    folder: Path, *, step: float, origin: tuple[float, float], size: tuple[int, int], **options: Any
) -> list[str]:
    cols, rows = size
    return quadrant_tiles(
        folder,
        origin=origin,
        step=step,
        cols=cols,
        rows=rows,
        split_col=cols // 2,
        split_row=rows // 2,
        **options,
    )


def write_boundary(data_dir: Path, rectangle: tuple[float, float, float, float]) -> Path:
    def project(coordinates: NDArray[np.float64]) -> NDArray[np.float64]:
        east, north = lonlat_to_analysis_array(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((east, north))

    ring = shapely.segmentize(box(*rectangle), 0.001)
    geometry = shapely.transform(MultiPolygon([ring]), project)
    folder = data_dir / "raw" / "osm_gyeongju"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "boundary.gpkg"
    gpd.GeoDataFrame({"name": ["시험 경계"], "osm_id": [1]}, geometry=[geometry], crs=5179).to_file(
        path, layer="boundary", driver="GPKG"
    )
    return path


@dataclass
class RasterRig:
    data_dir: Path
    dem_tiles: list[str]
    landcover_tiles: list[str]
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

    def folder(self, dataset_id: str) -> Path:
        return self.data_dir / "raw" / dataset_id

    def manifest(self, dataset_id: str) -> Manifest:
        manifest = read_manifest(self.folder(dataset_id) / MANIFEST_FILENAME)
        assert manifest is not None
        return manifest


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[RasterRig]:
    dem = make_tiles(
        tmp_path / "dem_tiles",
        step=DEM_STEP,
        origin=DEM_ORIGIN,
        size=DEM_SIZE,
        values=elevation_at,
        dtype="float32",
    )
    landcover = make_tiles(
        tmp_path / "wc_tiles",
        step=LANDCOVER_STEP,
        origin=(TILE_WEST, TILE_NORTH),
        size=LANDCOVER_SIZE,
        values=landcover_at,
        dtype="uint8",
    )
    monkeypatch.setattr(raster_datasets, "dem_tiles", lambda: tuple(dem))
    monkeypatch.setattr(raster_datasets, "landcover_tiles", lambda: tuple(landcover))
    write_boundary(tmp_path / "data", BOUNDARY)
    made = RasterRig(tmp_path / "data", dem, landcover)
    yield made
    for client in made.clients:
        client.close()


def read_tif(path: Path) -> tuple[Any, NDArray[Any]]:
    with rasterio.open(path) as dataset:
        return dataset.profile, dataset.read(1)


def test_the_elevation_is_the_source_pixels_over_the_boundary_and_its_margin(
    rig: RasterRig,
) -> None:
    outcome = fetch_dem(rig.new_run())

    assert (outcome.state, outcome.requests) == ("fetched", 0)
    path = rig.folder("cop_dem_glo30") / "dem.tif"
    profile, data = read_tif(path)
    assert outcome.record_count == data.size
    assert profile["crs"].to_epsg() == 4326
    assert profile["dtype"] == "float32"
    assert profile["nodata"] is None
    assert (profile["tiled"], profile["compress"]) == (True, "deflate")
    transform = profile["transform"]
    west, north = transform.c, transform.f
    south, east = north + data.shape[0] * transform.e, west + data.shape[1] * transform.a
    assert west == pytest.approx(BOUNDARY[0] - 0.05, abs=DEM_STEP)
    assert west <= BOUNDARY[0] - 0.05 + 1e-9
    assert south <= BOUNDARY[1] - 0.05 + 1e-9
    assert east >= BOUNDARY[2] + 0.05 - 1e-9
    assert north >= BOUNDARY[3] + 0.05 - 1e-9
    # 원본 격자의 화소를 그대로 옮겼다(다시 표본화하지 않는다).
    col0 = (west - DEM_ORIGIN[0]) / DEM_STEP
    row0 = (DEM_ORIGIN[1] - north) / DEM_STEP
    assert col0 == pytest.approx(round(col0), abs=1e-6)
    assert row0 == pytest.approx(round(row0), abs=1e-6)
    rows, cols = np.mgrid[
        round(row0) : round(row0) + data.shape[0], round(col0) : round(col0) + data.shape[1]
    ]
    assert np.array_equal(data, elevation_at(rows, cols).astype("float32"))
    assert [path.name for path in sorted(rig.folder("cop_dem_glo30").iterdir())] == [
        "dem.tif",
        "manifest.json",
    ]


def test_the_land_cover_keeps_its_codes_and_the_nodata_value(rig: RasterRig) -> None:
    outcome = fetch_landcover(rig.new_run())

    assert outcome.state == "fetched"
    profile, data = read_tif(rig.folder("esa_worldcover_2021") / "landcover.tif")
    assert profile["dtype"] == "uint8"
    assert profile["nodata"] == 0
    assert (profile["tiled"], profile["compress"]) == (True, "deflate")
    assert set(np.unique(data)) <= {0, 10, 50, 80}
    assert outcome.quality_summary["fail"] == 0


def test_the_manifest_records_what_was_read(rig: RasterRig) -> None:
    fetch_dem(rig.new_run())

    manifest = rig.manifest("cop_dem_glo30")
    assert manifest.retrieved_at == FIXED_NOW
    _profile, data = read_tif(rig.folder("cop_dem_glo30") / "dem.tif")
    assert manifest.record_count == data.size
    assert manifest.counts == {"pixels": data.size}
    assert [entry.path for entry in manifest.files] == ["dem.tif"]
    assert changed_files(manifest, rig.folder("cop_dem_glo30")) == []
    assert manifest.inputs["requested_bounds"] == "129.150000,35.770000,129.290000,35.900000"
    assert len(manifest.inputs["tiles"]) == 64
    assert manifest.details["tiles"] == rig.dem_tiles
    assert manifest.details["requested_bounds"] == [129.15, 35.77, 129.29, 35.9]
    assert manifest.details["width"] == data.shape[1]
    assert manifest.details["height"] == data.shape[0]
    assert [check.check_id for check in manifest.quality] == [
        "coverage",
        "margin_3km",
        "empty_values",
        "value_range",
        "cheomseongdae",
    ]


def test_a_second_run_reads_no_tile(rig: RasterRig) -> None:
    fetch_dem(rig.new_run())
    fetch_landcover(rig.new_run())
    for tile in [*rig.dem_tiles, *rig.landcover_tiles]:
        Path(tile).unlink()

    dem = fetch_dem(rig.new_run())
    landcover = fetch_landcover(rig.new_run())

    assert (dem.state, landcover.state) == ("skipped", "skipped")
    assert dem.record_count == rig.manifest("cop_dem_glo30").record_count


def test_force_and_a_damaged_output_read_again(rig: RasterRig) -> None:
    fetch_dem(rig.new_run())

    forced = fetch_dem(rig.new_run(force=True))
    (rig.folder("cop_dem_glo30") / "dem.tif").write_bytes(b"damaged")
    repaired = fetch_dem(rig.new_run())

    assert (forced.state, repaired.state) == ("fetched", "fetched")
    assert changed_files(rig.manifest("cop_dem_glo30"), rig.folder("cop_dem_glo30")) == []


def test_a_boundary_with_another_extent_is_read_again(rig: RasterRig) -> None:
    fetch_dem(rig.new_run())
    write_boundary(rig.data_dir, (129.20, 35.82, 129.23, 35.85))

    outcome = fetch_dem(rig.new_run())

    assert outcome.state == "fetched"
    assert rig.manifest("cop_dem_glo30").inputs["requested_bounds"].startswith("129.150000,")
    assert ",129.280000," in rig.manifest("cop_dem_glo30").inputs["requested_bounds"]


@pytest.mark.parametrize("fetch", [fetch_dem, fetch_landcover])
def test_without_the_boundary_it_says_to_get_osm_first(rig: RasterRig, fetch: Any) -> None:
    (rig.folder("osm_gyeongju") / "boundary.gpkg").unlink()

    with pytest.raises(PrerequisiteError, match="osm_gyeongju"):
        fetch(rig.new_run())


def test_a_damaged_boundary_is_a_prerequisite_problem(rig: RasterRig) -> None:
    (rig.folder("osm_gyeongju") / "boundary.gpkg").write_bytes(b"not a geopackage")

    with pytest.raises(PrerequisiteError, match="osm_gyeongju"):
        fetch_dem(rig.new_run())


def test_tiles_that_do_not_reach_far_enough_save_nothing(
    rig: RasterRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetch_dem(rig.new_run())
    before = (rig.folder("cop_dem_glo30") / "dem.tif").read_bytes()
    # 오른쪽 두 타일을 뺀다.
    monkeypatch.setattr(raster_datasets, "dem_tiles", lambda: (rig.dem_tiles[0], rig.dem_tiles[2]))

    with pytest.raises(QualityFailedError) as caught:
        fetch_dem(rig.new_run(force=True))

    failed = {check.check_id for check in caught.value.checks if check.status == "fail"}
    assert {"coverage", "margin_3km", "empty_values"} <= failed
    assert (rig.folder("cop_dem_glo30") / "dem.tif").read_bytes() == before
    assert [path.name for path in sorted(rig.folder("cop_dem_glo30").iterdir())] == [
        "dem.tif",
        "manifest.json",
    ]


def test_an_unknown_land_cover_code_saves_nothing(
    rig: RasterRig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def with_odd_code(rows: NDArray[np.int64], cols: NDArray[np.int64]) -> Any:
        codes = landcover_at(rows, cols)
        codes[rows % 500 == 250] = 55
        return codes

    odd = make_tiles(
        tmp_path / "odd_tiles",
        step=LANDCOVER_STEP,
        origin=(TILE_WEST, TILE_NORTH),
        size=LANDCOVER_SIZE,
        values=with_odd_code,
        dtype="uint8",
    )
    monkeypatch.setattr(raster_datasets, "landcover_tiles", lambda: tuple(odd))

    with pytest.raises(QualityFailedError) as caught:
        fetch_landcover(rig.new_run())

    assert any(c.check_id == "known_codes" and c.status == "fail" for c in caught.value.checks)
    assert not (rig.folder("esa_worldcover_2021") / "landcover.tif").exists()
    assert not (rig.folder("esa_worldcover_2021") / MANIFEST_FILENAME).exists()


def test_a_refusal_is_not_turned_into_a_quality_problem(
    rig: RasterRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*args: Any, **kwargs: Any) -> Any:
        raise rasterio.errors.RasterioIOError("HTTP response code: 403")

    monkeypatch.setattr(raster_datasets, "dem_tiles", lambda: ("https://example.invalid/a.tif",))
    context = rig.new_run()
    monkeypatch.setattr(rasterio, "open", refused)

    with pytest.raises(SourceRefusedError):
        fetch_dem(context)

    assert not (rig.folder("cop_dem_glo30") / MANIFEST_FILENAME).exists()


def test_a_saved_raster_counts_as_a_saved_file(
    rig: RasterRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_open = rasterio.open

    def refused_for_the_web(fp: Any, *args: Any, **kwargs: Any) -> Any:
        if str(fp).startswith("/vsicurl/"):
            raise rasterio.errors.RasterioIOError("HTTP response code: 403")
        return real_open(fp, *args, **kwargs)

    monkeypatch.setattr(
        runner,
        "REGISTRY",
        (
            IngestSpec(DEM_ID, fetch_dem),
            IngestSpec(LANDCOVER_ID, fetch_landcover),
        ),
    )
    monkeypatch.setattr(
        raster_datasets, "landcover_tiles", lambda: ("https://example.invalid/wc.tif",)
    )
    monkeypatch.setattr(rasterio, "open", refused_for_the_web)

    report = runner.run_fetch(rig.new_run())

    assert isinstance(report.error, SourceRefusedError)
    assert report.failed_dataset == LANDCOVER_ID
    assert [outcome.dataset_id for outcome in report.outcomes] == [DEM_ID]
    assert report.saved_files == 1
    assert report.error.saved_count == 1


def test_the_tile_addresses_are_the_agreed_ones() -> None:
    dem = "https://copernicus-dem-30m.s3.amazonaws.com/"
    dem_names = [
        f"Copernicus_DSM_COG_10_N{lat}_00_E{lon}_00_DEM"
        for lat in ("35", "36")
        for lon in ("128", "129")
    ]
    assert [f"{dem}{name}/{name}.tif" for name in dem_names] == list(raster_datasets.dem_tiles())
    cover = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    corners = ("N33E126", "N33E129", "N36E126", "N36E129")
    expected = [f"{cover}ESA_WorldCover_10m_2021_v200_{corner}_Map.tif" for corner in corners]
    assert list(raster_datasets.landcover_tiles()) == expected
    assert raster_datasets.MARGIN_DEG == 0.05

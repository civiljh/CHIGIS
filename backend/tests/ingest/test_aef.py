"""`aef_embeddings_2021` 수집. 타일은 작은 시험용 파일이며 실제 위성 임베딩이 아니다.

가짜 타일의 값은 화소의 위치(EPSG:32652의 10m 번호)로 정한다. 저장한 화소의 좌표에서 같은 값이
나오면 조각을 붙인 자리와 행 뒤집기가 모두 맞는 것이다.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import numpy as np
import pytest
import rasterio
import rasterio.errors
from numpy.typing import NDArray
from rasterio.transform import Affine
from shapely.geometry import MultiPolygon, Polygon

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files, read_manifest
from chigis.catalog.store import load_catalog
from chigis.ingest import aef, remote_raster, runner
from chigis.ingest.aef import AEF_ID, BAND_COUNT, NODATA, OUTPUT_NAME, fetch_aef
from chigis.ingest.context import FetchContext
from chigis.ingest.errors import (
    FetchError,
    InvalidDownloadError,
    PrerequisiteError,
    QualityFailedError,
    SourceRefusedError,
)
from chigis.ingest.http import PoliteClient
from chigis.ingest.registry import IngestSpec
from tests.data_support import FIXED_NOW, FakeClock, RecordingReporter

REPO_ROOT = Path(__file__).resolve().parents[3]

# 시험 경계(EPSG:32652): 두 타일의 경계선(x=500000)에 걸친 600m×400m
BOUNDARY = (499_700, 3_960_000, 500_300, 3_960_400)  # 서, 남, 동, 북
# 경계를 700m 넓힌 저장 범위: 200×180화소
WINDOW = (499_000, 3_959_300, 501_000, 3_961_100)
WIDTH, HEIGHT = 200, 180
SPLIT = 500_000  # 두 타일이 맞닿는 곳(실제 자료와 같다)
TILE_WEST, TILE_EAST = 498_600, 501_500
TILE_SOUTH, TILE_NORTH = 3_958_800, 3_961_600
BLOCK = 64  # 시험용 원본 블록 크기
# 위 범위를 64화소 블록으로 나눈 조각 수: 서쪽 타일 3열×4행, 동쪽 타일 2열×4행
UNITS = 20


def value_at(band: int, gx: NDArray[np.int64], gy: NDArray[np.int64]) -> NDArray[np.int64]:
    """화소 번호(x//10, y//10)로 정하는 값. -128(자료 없음)은 나오지 않는다."""
    return ((gx * (band % 7 + 1) + gy * (band % 5 + 3) + band) % 255) - 127


def write_fake_tile(
    path: Path,
    *,
    west: int,
    east: int,
    holes: Sequence[tuple[int, int]] = (),
    hole_bands: Sequence[int] = range(BAND_COUNT),
    crs: str = "EPSG:32652",
    dtype: str = "int8",
    bands: int = BAND_COUNT,
    nodata: int = NODATA,
    names: Sequence[str] = aef.BAND_NAMES,
    bottom_up: bool = True,
) -> str:
    """남쪽에서 북쪽으로 행이 놓인(세로 해상도가 양수인) 가짜 타일."""
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = (east - west) // 10, (TILE_NORTH - TILE_SOUTH) // 10
    gx, gy = np.meshgrid(west // 10 + np.arange(width), TILE_SOUTH // 10 + np.arange(height))
    data = np.stack([value_at(band, gx, gy) for band in range(bands)]).astype(dtype)
    for hole_x, hole_y in holes:  # 화소 번호
        column, row = hole_x - west // 10, hole_y - TILE_SOUTH // 10
        if 0 <= column < width:
            for band in hole_bands:
                data[band, row, column] = nodata
    transform = (
        Affine(10, 0, west, 0, 10, TILE_SOUTH)
        if bottom_up
        else Affine(10, 0, west, 0, -10, TILE_NORTH)
    )
    profile: dict[str, Any] = {
        "driver": "GTiff",
        "width": width,
        "height": height,
        "count": bands,
        "dtype": dtype,
        "crs": crs,
        "transform": transform,
        "nodata": nodata,
        "tiled": True,
        "blockxsize": BLOCK,
        "blockysize": BLOCK,
        "interleave": "band",
        "compress": "zstd",
    }
    with rasterio.open(path, "w", **profile) as dataset:
        dataset.write(data)
        for index, name in enumerate(names[:bands]):
            dataset.set_band_description(index + 1, name)
    return str(path)


def fake_tiles(folder: Path, **options: Any) -> tuple[str, str]:
    return (
        write_fake_tile(folder / "west.tiff", west=TILE_WEST, east=SPLIT, **options),
        write_fake_tile(folder / "east.tiff", west=SPLIT, east=TILE_EAST, **options),
    )


def use_tiles(monkeypatch: pytest.MonkeyPatch, tiles: tuple[str, ...]) -> None:
    """받을 타일 주소를 시험용 파일로 바꾼다."""
    monkeypatch.setattr(aef, "tile_urls", lambda: tiles)


def write_boundary(data_dir: Path, rectangle: tuple[int, int, int, int] = BOUNDARY) -> None:
    west, south, east, north = rectangle
    x, y = aef.embedding_to_analysis(
        np.array([west, east, east, west], dtype=np.float64),
        np.array([south, south, north, north], dtype=np.float64),
    )
    geometry = MultiPolygon([Polygon(np.column_stack((x, y)))])
    folder = data_dir / "raw" / "osm_gyeongju"
    folder.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame({"name": ["시험 경계"]}, geometry=[geometry], crs=5179)
    frame.to_file(folder / "boundary.gpkg", layer="boundary", driver="GPKG")


@dataclass
class AefRig:
    data_dir: Path
    reporter: RecordingReporter = field(default_factory=RecordingReporter)
    clients: list[PoliteClient] = field(default_factory=list)

    def new_run(self, *, force: bool = False) -> FetchContext:
        def nobody(request: httpx.Request) -> httpx.Response:
            raise AssertionError(f"임베딩 수집이 httpx로 요청했습니다: {request.url}")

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

    @property
    def folder(self) -> Path:
        return self.data_dir / "raw" / AEF_ID

    def manifest(self) -> Manifest:
        manifest = read_manifest(self.folder / MANIFEST_FILENAME)
        assert manifest is not None
        return manifest

    def blocks(self) -> list[Path]:
        return sorted((self.folder / aef.BLOCKS_DIRNAME).glob("*.npy"))


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[AefRig]:
    use_tiles(monkeypatch, fake_tiles(tmp_path / "tiles"))
    monkeypatch.setattr(aef, "SOURCE_BLOCK", BLOCK)
    write_boundary(tmp_path / "data")
    made = AefRig(tmp_path / "data")
    yield made
    for client in made.clients:
        client.close()


@dataclass
class Watch:
    """타일을 열고 읽는 것을 적는다. `fail_at`번째 읽기에서는 오류를 낸다."""

    fail_at: int | None = None
    message: str = ""
    fail_open: str | None = None
    opened: list[str] = field(default_factory=list)
    reads: list[tuple[str, int, int]] = field(default_factory=list)
    options: list[tuple[str | None, ...]] = field(default_factory=list)


class _Watched:
    def __init__(self, dataset: Any, source: str, watch: Watch) -> None:
        self._dataset, self._source, self._watch = dataset, source, watch

    def __getattr__(self, name: str) -> Any:
        return getattr(self._dataset, name)

    def read(self, *args: Any, **kwargs: Any) -> Any:
        window = kwargs["window"]
        self._watch.reads.append((self._source, int(window.col_off), int(window.row_off)))
        self._watch.options.append(
            tuple(
                remote_raster.current_option(name)
                for name in (
                    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS",
                    "GDAL_HTTP_MULTIRANGE",
                    "GDAL_HTTP_MULTIPLEX",
                    "GDAL_HTTP_RETRY_CODES",
                )
            )
        )
        if len(self._watch.reads) == self._watch.fail_at:
            raise rasterio.errors.RasterioIOError(self._watch.message)
        return self._dataset.read(*args, **kwargs)


def watch_tiles(monkeypatch: pytest.MonkeyPatch, **options: Any) -> Watch:
    watch = Watch(**options)
    real_open = rasterio.open

    def opening(fp: Any, *args: Any, **kwargs: Any) -> Any:
        source = str(fp)
        if source not in aef.tile_urls():
            return real_open(fp, *args, **kwargs)
        watch.opened.append(source)
        if watch.fail_open is not None:
            raise rasterio.errors.RasterioIOError(watch.fail_open)
        return _Watched(real_open(fp, *args, **kwargs), source, watch)

    monkeypatch.setattr(rasterio, "open", opening)
    return watch


def expected_pixels(holes: Sequence[tuple[int, int]] = ()) -> NDArray[np.int8]:
    """저장 격자(북쪽이 위)의 각 화소 중심 좌표로 구한 값."""
    west, _south, _east, north = WINDOW
    center_x = west + 5 + 10 * np.arange(WIDTH)
    center_y = north - 5 - 10 * np.arange(HEIGHT)
    gx, gy = np.meshgrid(center_x // 10, center_y // 10)
    data = np.stack([value_at(band, gx, gy) for band in range(BAND_COUNT)]).astype(np.int8)
    for hole_x, hole_y in holes:
        data[:, (gx == hole_x) & (gy == hole_y)] = NODATA
    return data


def read_saved(rig: AefRig) -> NDArray[np.int8]:
    with rasterio.open(rig.folder / OUTPUT_NAME) as saved:
        data: NDArray[np.int8] = saved.read()
    return data


def test_the_saved_pixels_are_the_source_pixels_at_the_same_places(rig: AefRig) -> None:
    outcome = fetch_aef(rig.new_run())

    assert (outcome.state, outcome.requests, outcome.record_count) == ("fetched", 0, WIDTH * HEIGHT)
    with rasterio.open(rig.folder / OUTPUT_NAME) as saved:
        assert saved.crs.to_epsg() == 32652
        assert saved.transform == Affine(10, 0, 499_000, 0, -10, 3_961_100)  # 북쪽이 위
        assert (saved.width, saved.height, saved.count) == (WIDTH, HEIGHT, BAND_COUNT)
        assert saved.dtypes == ("int8",) * BAND_COUNT
        assert saved.nodata == -128
        assert saved.descriptions == aef.BAND_NAMES
        profile = saved.profile
        assert (profile["tiled"], profile["interleave"], profile["compress"]) == (
            True,
            "band",
            "zstd",
        )
        # 알려진 좌표의 화소: 저장 범위의 네 모서리와 두 타일이 맞닿는 곳의 양쪽
        points = [
            (499_005.0, 3_961_095.0),
            (500_995.0, 3_961_095.0),
            (499_005.0, 3_959_305.0),
            (500_995.0, 3_959_305.0),
            (499_995.0, 3_960_205.0),
            (500_005.0, 3_960_205.0),
        ]
        for (x, y), values in zip(points, saved.sample(points), strict=True):
            gx, gy = np.array(int(x // 10)), np.array(int(y // 10))
            assert list(values) == [int(value_at(band, gx, gy)) for band in range(BAND_COUNT)]
        data = saved.read()
    np.testing.assert_array_equal(data, expected_pixels())


def test_the_manifest_records_the_window_and_the_license(rig: AefRig) -> None:
    fetch_aef(rig.new_run())

    manifest = rig.manifest()
    assert manifest.record_count == WIDTH * HEIGHT
    assert manifest.counts == {"pixels": WIDTH * HEIGHT, "bands": BAND_COUNT}
    assert manifest.details["window_bounds"] == [float(value) for value in WINDOW]
    assert manifest.details["city_pixels_with_value"] == 1.0
    assert manifest.details["license"] == "CC BY 4.0"
    assert manifest.details["attribution"] == [aef.ATTRIBUTION]
    assert [check.check_id for check in manifest.quality] == [
        "crs",
        "format",
        "tile_grid",
        "nodata_consistency",
        "coverage",
    ]
    assert {check.status for check in manifest.quality} == {"pass"}
    assert changed_files(manifest, rig.folder) == []
    assert not (rig.folder / aef.BLOCKS_DIRNAME).exists()
    assert not list(rig.folder.rglob("*.part"))


def test_the_catalog_names_the_same_license_and_attribution() -> None:
    catalog = load_catalog(REPO_ROOT / "data" / "catalog" / "datasets.json")
    record = {entry.dataset_id: entry for entry in catalog}[AEF_ID]

    assert record.attribution == [aef.ATTRIBUTION]
    assert "CC BY 4.0" in (record.license or "")
    assert (record.license_status, record.data_status) == ("confirmed", "real")
    assert (record.crs, record.valid_time) == (aef.EMBEDDING_CRS, str(aef.YEAR))


def test_nodata_stays_at_the_same_place(
    rig: AefRig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 경계 안의 서쪽 타일 화소 하나와 경계 밖 동쪽 타일 화소 하나를 비운다.
    holes = [(49_975, 396_010), (50_080, 395_950)]
    use_tiles(monkeypatch, fake_tiles(tmp_path / "holes", holes=holes))

    fetch_aef(rig.new_run())

    np.testing.assert_array_equal(read_saved(rig), expected_pixels(holes))
    share = rig.manifest().details["city_pixels_with_value"]
    assert share == pytest.approx(1 - 1 / 2400, abs=1e-6)  # 경계 안은 60×40화소


def test_the_gdal_options_are_only_for_this_collector(
    rig: AefRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch = watch_tiles(monkeypatch)

    fetch_aef(rig.new_run())

    assert set(watch.options) == {(".tiff", "SERIAL", "NO", "500,502,503,504")}
    assert remote_raster.GDAL_OPTIONS["CPL_VSIL_CURL_ALLOWED_EXTENSIONS"] == ".tif"


def test_each_block_is_read_once_and_a_second_run_reads_nothing(
    rig: AefRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch = watch_tiles(monkeypatch)

    fetch_aef(rig.new_run())
    assert len(watch.reads) == len(set(watch.reads)) == UNITS
    watch.opened.clear()
    watch.reads.clear()
    outcome = fetch_aef(rig.new_run())

    assert outcome.state == "skipped"
    assert (watch.opened, watch.reads) == ([], [])


def test_a_broken_connection_is_resumed_without_reading_a_block_twice(
    rig: AefRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch = watch_tiles(monkeypatch, fail_at=4, message="CURL error: Connection reset by peer")

    with pytest.raises(FetchError):
        fetch_aef(rig.new_run())

    assert not (rig.folder / OUTPUT_NAME).exists()
    assert not (rig.folder / MANIFEST_FILENAME).exists()
    assert len(rig.blocks()) == 3
    assert not list(rig.folder.rglob("*.part"))
    received = watch.reads[:3]
    watch.reads.clear()
    watch.fail_at = None

    outcome = fetch_aef(rig.new_run())

    assert outcome.state == "fetched"
    assert len(watch.reads) == UNITS - 3
    assert not set(received) & set(watch.reads)
    np.testing.assert_array_equal(read_saved(rig), expected_pixels())
    assert not (rig.folder / aef.BLOCKS_DIRNAME).exists()


def test_a_damaged_block_is_read_again(rig: AefRig, monkeypatch: pytest.MonkeyPatch) -> None:
    watch = watch_tiles(monkeypatch, fail_at=4, message="timeout")
    with pytest.raises(FetchError):
        fetch_aef(rig.new_run())
    damaged = rig.blocks()[0]
    damaged.write_bytes(damaged.read_bytes()[:100])
    watch.reads.clear()
    watch.fail_at = None

    fetch_aef(rig.new_run())

    assert len(watch.reads) == UNITS - 2
    np.testing.assert_array_equal(read_saved(rig), expected_pixels())


def test_it_is_fetched_only_when_named(rig: AefRig) -> None:
    report = runner.run_fetch(rig.new_run(), [AEF_ID])

    assert report.error is None
    assert [(o.dataset_id, o.state) for o in report.outcomes] == [(AEF_ID, "fetched")]
    assert report.saved_files == 1  # 지운 블록은 세지 않는다
    assert AEF_ID not in [spec.dataset_id for spec in runner.select_specs(None)]


@pytest.mark.parametrize("status", [403, 429])
def test_a_refusal_stops_at_once_and_keeps_what_arrived(
    rig: AefRig, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    watch = watch_tiles(monkeypatch, fail_at=3, message=f"HTTP response code: {status}")
    monkeypatch.setattr(runner, "REGISTRY", (IngestSpec(AEF_ID, fetch_aef, optional=True),))

    report = runner.run_fetch(rig.new_run(), [AEF_ID])

    assert isinstance(report.error, SourceRefusedError)
    assert len(watch.reads) == 3  # 거부된 뒤에는 더 요청하지 않는다
    assert (report.saved_files, report.error.saved_count) == (2, 2)
    assert len(rig.blocks()) == 2
    assert not (rig.folder / OUTPUT_NAME).exists()
    assert not (rig.folder / MANIFEST_FILENAME).exists()


def test_a_refusal_when_opening_reads_no_pixel(
    rig: AefRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch = watch_tiles(monkeypatch, fail_open="HTTP response code: 403")

    with pytest.raises(SourceRefusedError):
        fetch_aef(rig.new_run())

    assert (len(watch.opened), watch.reads) == (1, [])


@pytest.mark.parametrize(
    "options",
    [
        {"crs": "EPSG:32651"},
        {"bottom_up": False},
        {"bands": 63},
        {"names": tuple(f"B{number:02d}" for number in range(BAND_COUNT))},
        {"dtype": "int16"},
        {"nodata": 0},
    ],
    ids=["crs", "top-down", "bands", "names", "dtype", "nodata"],
)
def test_a_tile_of_another_format_is_refused_before_reading(
    rig: AefRig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, options: dict[str, Any]
) -> None:
    use_tiles(monkeypatch, fake_tiles(tmp_path / "other", **options))
    watch = watch_tiles(monkeypatch)

    with pytest.raises(InvalidDownloadError):
        fetch_aef(rig.new_run())

    assert watch.reads == []
    assert not (rig.folder / OUTPUT_NAME).exists()


def test_tiles_that_leave_a_gap_are_refused_before_reading(
    rig: AefRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_tiles(monkeypatch, aef.tile_urls()[:1])
    watch = watch_tiles(monkeypatch)

    with pytest.raises(InvalidDownloadError, match="덮지 않습니다"):
        fetch_aef(rig.new_run())

    assert watch.reads == []


def test_a_band_with_its_own_nodata_fails_and_keeps_the_blocks(
    rig: AefRig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tiles = fake_tiles(tmp_path / "odd", holes=[(49_975, 396_010)], hole_bands=[5])
    use_tiles(monkeypatch, tiles)

    with pytest.raises(QualityFailedError) as caught:
        fetch_aef(rig.new_run())

    statuses = {check.check_id: check.status for check in caught.value.checks}
    assert statuses["nodata_consistency"] == "fail"
    assert not (rig.folder / OUTPUT_NAME).exists()
    assert not (rig.folder / MANIFEST_FILENAME).exists()
    assert len(rig.blocks()) == UNITS  # 다시 받지 않도록 남겨 둔다


@pytest.mark.parametrize(("count", "status"), [(24, "pass"), (48, "warn"), (300, "fail")])
def test_missing_pixels_inside_the_city_are_judged(
    rig: AefRig, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, count: int, status: str
) -> None:
    # 경계 안 2400화소 가운데 count개를 비운다(24개면 정확히 99%다).
    holes = [(49_970 + number % 60, 396_000 + number // 60) for number in range(count)]
    use_tiles(monkeypatch, fake_tiles(tmp_path / "sea", holes=holes))

    if status == "fail":
        with pytest.raises(QualityFailedError):
            fetch_aef(rig.new_run())
        assert not (rig.folder / OUTPUT_NAME).exists()
        return
    fetch_aef(rig.new_run())

    check = {check.check_id: check for check in rig.manifest().quality}["coverage"]
    assert check.status == status
    assert check.value == pytest.approx(1 - count / 2400, abs=1e-6)


def test_force_and_a_damaged_output_read_again(
    rig: AefRig, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch = watch_tiles(monkeypatch)
    fetch_aef(rig.new_run())
    watch.reads.clear()

    assert fetch_aef(rig.new_run(force=True)).state == "fetched"
    assert len(watch.reads) == UNITS
    (rig.folder / OUTPUT_NAME).write_bytes(b"broken")
    watch.reads.clear()

    assert fetch_aef(rig.new_run()).state == "fetched"
    assert len(watch.reads) == UNITS
    np.testing.assert_array_equal(read_saved(rig), expected_pixels())


def test_without_the_boundary_it_says_to_get_osm_first(rig: AefRig) -> None:
    (rig.data_dir / "raw" / "osm_gyeongju" / "boundary.gpkg").unlink()

    with pytest.raises(PrerequisiteError, match="osm_gyeongju"):
        fetch_aef(rig.new_run())


def test_the_real_window_needs_thirty_blocks() -> None:
    # 2026-12 확인한 실제 타일의 위치(8192×8192)와 경주시 범위. 타일을 읽지 않고 나누기만 본다.
    grid = aef.Grid(496_600.0, 3_993_490.0, 5_416, 5_079)
    west = aef.Tile("west", 418_080.0, 3_932_160.0, 8_192, 8_192)
    east = aef.Tile("east", 500_000.0, 3_932_160.0, 8_192, 8_192)

    units = [*aef.units_of(west, grid), *aef.units_of(east, grid)]

    assert (len(aef.units_of(west, grid)), len(aef.units_of(east, grid))) == (5, 25)
    assert min(unit.col for unit in aef.units_of(west, grid)) == 7_852
    covered = np.zeros((grid.height, grid.width), dtype=np.int8)
    for unit in units:
        covered[unit.target] += 1
    assert (covered == 1).all()  # 빈 곳도 겹친 곳도 없다


def test_the_tile_addresses_are_the_agreed_ones() -> None:
    base = (
        "https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop/tge-labs/aef/v1/"
        "annual/2021/52N/"
    )
    assert (
        f"{base}xgaj4dij8ckxeudoh-0000000000-0000008192.tiff",
        f"{base}xw7zlq3jk83rqt229-0000000000-0000000000.tiff",
    ) == aef.tile_urls()

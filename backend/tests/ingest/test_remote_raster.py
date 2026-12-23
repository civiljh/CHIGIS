"""타일에서 필요한 범위만 읽어 이어 붙이기. 타일은 시험용 로컬 파일이다."""

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
import rasterio.errors

from chigis.ingest import remote_raster
from chigis.ingest.errors import FetchError, InvalidDownloadError, SourceRefusedError
from chigis.ingest.remote_raster import GDAL_OPTIONS, Bounds, Mosaic, gdal_path, read_mosaic
from tests.ingest.raster_support import DEM_STEP, quadrant_tiles, write_tile

# Copernicus DEM처럼 화소 중심이 정수 초에 놓여, 격자 모서리가 반 화소 어긋난다.
ORIGIN = (129.0 - DEM_STEP / 2, 36.0 + DEM_STEP / 2)
COLS, ROWS = 200, 160


def global_value(rows: Any, cols: Any) -> Any:
    return rows * 1_000 + cols


@pytest.fixture
def tiles(tmp_path: Path) -> list[str]:
    return quadrant_tiles(
        tmp_path / "tiles",
        origin=ORIGIN,
        step=DEM_STEP,
        cols=COLS,
        rows=ROWS,
        split_col=90,
        split_row=70,
        values=global_value,
        dtype="float32",
    )


def mosaic(sources: list[str], bounds: Bounds) -> Mosaic:
    return read_mosaic(
        sources, bounds, step=DEM_STEP, dtype="float32", fill=np.nan, label="시험 DEM"
    )


def bounds_of(col0: float, row0: float, col1: float, row1: float) -> Bounds:
    """전역 화소 좌표의 직사각형을 (west, south, east, north)로 바꾼다."""
    west, north = ORIGIN
    return (
        west + col0 * DEM_STEP,
        north - row1 * DEM_STEP,
        west + col1 * DEM_STEP,
        north - row0 * DEM_STEP,
    )


def test_the_window_is_widened_outward_to_the_source_grid(tiles: list[str]) -> None:
    requested = bounds_of(30.3, 40.7, 150.2, 100.5)

    result = mosaic(tiles, requested)

    rows, cols = np.mgrid[40:101, 30:151]
    assert np.array_equal(result.data, global_value(rows, cols).astype("float32"))
    assert result.covered.all()
    assert result.transform.a == pytest.approx(DEM_STEP)
    assert result.transform.e == pytest.approx(-DEM_STEP)
    assert result.transform.c == pytest.approx(ORIGIN[0] + 30 * DEM_STEP, abs=1e-12)
    assert result.transform.f == pytest.approx(ORIGIN[1] - 40 * DEM_STEP, abs=1e-12)
    west, south, east, north = result.bounds
    assert west <= requested[0]
    assert south <= requested[1]
    assert east >= requested[2]
    assert north >= requested[3]
    assert east - requested[2] < DEM_STEP
    assert result.tiles == tuple(tiles)


def test_bounds_on_a_pixel_edge_are_not_widened_further(tiles: list[str]) -> None:
    result = mosaic(tiles, bounds_of(10, 20, 30, 50))

    assert result.data.shape == (30, 20)


def test_what_no_tile_covers_stays_empty_and_is_marked(tiles: list[str]) -> None:
    result = mosaic(tiles, bounds_of(-10, 150, 20, 175))

    assert result.data.shape == (25, 30)
    assert np.isnan(result.data[:, :10]).all()
    assert np.isnan(result.data[10:, :]).all()
    assert not result.covered[:, :10].any()
    assert not result.covered[10:, :].any()
    assert result.covered[:10, 10:].all()
    assert result.data[0, 10] == global_value(150, 0)


def test_the_source_nodata_value_becomes_empty(tmp_path: Path) -> None:
    data = np.full((20, 20), 5.0, dtype="float32")
    data[3, 4] = -32767.0
    tile = write_tile(
        tmp_path / "a.tif",
        west=ORIGIN[0],
        north=ORIGIN[1],
        step=DEM_STEP,
        data=data,
        nodata=-32767.0,
    )

    result = mosaic([tile], bounds_of(0, 0, 10, 10))

    assert np.isnan(result.data[3, 4])
    assert result.covered[3, 4]
    assert np.nansum(result.data) == 99 * 5.0


def test_integer_tiles_keep_their_codes(tmp_path: Path) -> None:
    tile = write_tile(
        tmp_path / "a.tif",
        west=ORIGIN[0],
        north=ORIGIN[1],
        step=DEM_STEP,
        data=np.full((10, 10), 50, dtype="uint8"),
        nodata=0,
    )

    result = read_mosaic(
        [tile], bounds_of(0, 0, 12, 12), step=DEM_STEP, dtype="uint8", fill=0, label="시험"
    )

    assert result.data.dtype == np.uint8
    assert (result.data[:10, :10] == 50).all()
    assert (result.data[10:, :] == 0).all()


def test_a_tiny_rounding_error_in_the_tile_origin_is_accepted(
    tmp_path: Path, tiles: list[str]
) -> None:
    shifted = write_tile(
        tmp_path / "shifted.tif",
        west=ORIGIN[0] + 90 * DEM_STEP + 1e-10,
        north=ORIGIN[1],
        step=DEM_STEP,
        data=np.zeros((70, 110), dtype="float32"),
    )

    result = mosaic([tiles[0], shifted], bounds_of(0, 0, 100, 10))

    assert result.covered.all()
    assert (result.data[:, 90:] == 0).all()


@pytest.mark.parametrize(
    ("west", "north", "step", "message"),
    [
        (ORIGIN[0] + 90.3 * DEM_STEP, ORIGIN[1], DEM_STEP, "격자가 맞지 않습니다"),
        (ORIGIN[0] + 90 * DEM_STEP, ORIGIN[1] - 0.4 * DEM_STEP, DEM_STEP, "격자가 맞지 않습니다"),
        (ORIGIN[0] + 90 * DEM_STEP, ORIGIN[1], DEM_STEP * 2, "해상도"),
    ],
)
def test_tiles_on_another_grid_or_resolution_are_rejected(
    tmp_path: Path, tiles: list[str], west: float, north: float, step: float, message: str
) -> None:
    odd = write_tile(
        tmp_path / "odd.tif",
        west=west,
        north=north,
        step=step,
        data=np.zeros((10, 10), dtype="float32"),
    )

    with pytest.raises(InvalidDownloadError, match=message):
        mosaic([tiles[0], odd], bounds_of(0, 0, 100, 10))


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"crs": "EPSG:5179"}, "좌표계"),
        ({"crs": None}, "좌표계"),
        ({"bands": 2}, "밴드"),
        ({"data": np.zeros((10, 10), dtype="int16")}, "값 형식"),
    ],
)
def test_unexpected_tile_contents_are_rejected(
    tmp_path: Path, kwargs: dict[str, Any], message: str
) -> None:
    options: dict[str, Any] = {"data": np.zeros((10, 10), dtype="float32"), **kwargs}
    tile = write_tile(
        tmp_path / "bad.tif", west=ORIGIN[0], north=ORIGIN[1], step=DEM_STEP, **options
    )

    with pytest.raises(InvalidDownloadError, match=message):
        mosaic([tile], bounds_of(0, 0, 5, 5))


def test_a_tile_that_cannot_be_opened_is_a_fetch_error(tmp_path: Path) -> None:
    with pytest.raises(FetchError, match="시험 DEM에서 자료를 읽지 못했습니다"):
        mosaic([str(tmp_path / "nothing.tif")], bounds_of(0, 0, 5, 5))


@pytest.mark.parametrize(
    "message",
    [
        "HTTP response code: 403",
        "HTTP response code on https://example.invalid/x.tif: 429",
        "HTTP error code : 429",
    ],
)
def test_a_refusal_in_the_error_chain_stops_the_run(
    monkeypatch: pytest.MonkeyPatch, message: str
) -> None:
    def refused(*args: Any, **kwargs: Any) -> Any:
        try:
            raise rasterio.errors.RasterioIOError(message)
        except rasterio.errors.RasterioIOError as cause:
            raise rasterio.errors.RasterioIOError("could not open") from cause

    monkeypatch.setattr(rasterio, "open", refused)

    with pytest.raises(SourceRefusedError) as caught:
        mosaic(["https://example.invalid/x.tif"], bounds_of(0, 0, 5, 5))

    assert caught.value.label == "시험 DEM"
    assert caught.value.host == "example.invalid"
    assert caught.value.reason in ("HTTP 403", "HTTP 429")


def test_a_refusal_that_gdal_only_logs_also_stops_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(*args: Any, **kwargs: Any) -> Any:
        logging.getLogger("rasterio._env").warning("CPLE_AppDefined in HTTP response code: 403")
        raise rasterio.errors.RasterioIOError("does not exist in the file system")

    monkeypatch.setattr(rasterio, "open", refused)

    with pytest.raises(SourceRefusedError):
        mosaic(["https://example.invalid/x.tif"], bounds_of(0, 0, 5, 5))


@pytest.mark.parametrize(
    "message", ["HTTP response code: 500", "Connection timed out after 403 ms"]
)
def test_other_failures_are_fetch_errors(monkeypatch: pytest.MonkeyPatch, message: str) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise rasterio.errors.RasterioIOError(message)

    monkeypatch.setattr(rasterio, "open", broken)

    with pytest.raises(FetchError, match="읽지 못했습니다"):
        mosaic(["https://example.invalid/x.tif"], bounds_of(0, 0, 5, 5))


def test_web_addresses_are_read_through_vsicurl_and_local_files_directly() -> None:
    assert gdal_path("https://example.invalid/a.tif") == "/vsicurl/https://example.invalid/a.tif"
    assert gdal_path("/data/a.tif") == "/data/a.tif"


def test_tests_cannot_open_a_server_address() -> None:
    with pytest.raises(AssertionError, match="접속하려 했습니다"):
        mosaic(["https://example.invalid/x.tif"], bounds_of(0, 0, 5, 5))


def test_the_gdal_options_are_the_agreed_ones() -> None:
    assert GDAL_OPTIONS["GDAL_DISABLE_READDIR_ON_OPEN"] == "EMPTY_DIR"
    assert GDAL_OPTIONS["CPL_VSIL_CURL_ALLOWED_EXTENSIONS"] == ".tif"
    assert GDAL_OPTIONS["GDAL_HTTP_USERAGENT"] == "geo-data-fetcher/0.1"
    assert GDAL_OPTIONS["GDAL_HTTP_TIMEOUT"] == "60"
    assert GDAL_OPTIONS["GDAL_HTTP_MAX_RETRY"] == "2"
    # 403·429는 다시 시도하지 않는다.
    assert GDAL_OPTIONS["GDAL_HTTP_RETRY_CODES"] == "500,502,503,504"


def test_the_gdal_options_apply_while_reading(
    tiles: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str | None] = []
    real_open = rasterio.open

    def recording(*args: Any, **kwargs: Any) -> Any:
        seen.append(remote_raster.current_option("GDAL_HTTP_USERAGENT"))
        return real_open(*args, **kwargs)

    monkeypatch.setattr(rasterio, "open", recording)

    mosaic(tiles, bounds_of(0, 0, 5, 5))

    assert seen == ["geo-data-fetcher/0.1"] * 4

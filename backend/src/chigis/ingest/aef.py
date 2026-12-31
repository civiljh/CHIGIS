"""위성 임베딩(`aef_embeddings_2021`). 선택 자료라 `--only aef_embeddings_2021`로만 받는다.

AlphaEarth Foundations Satellite Embedding(2021년, UTM 52N, 10m, 64밴드 int8)의 COG 두 타일에서
도시 경계를 700m 넓힌 범위만 GDAL `/vsicurl/`로 읽는다. 타일 하나는 약 2.2GB라 통째로 받지
않는다.

- 원본은 행이 아래에서 위로(세로 해상도가 양수) 놓여 있다. 저장할 때 행만 뒤집어 북쪽이 위인
  GeoTIFF로 만들며 값은 바꾸지 않고 다시 표본화하지 않는다.
- 원본 블록(1,024×1,024 화소) 하나를 받을 때마다 `blocks/`에 둔다. 중간에 끊기면 다음 실행은 받아 둔
  블록을 다시 요청하지 않고 이어 받는다. 결과 파일을 다 만들면 블록은 지운다.
- 요청은 한 번에 하나만 보낸다(여러 범위를 동시에 요청하지 않게 끈다). 403·429는 다시 시도하지
  않고 멈춘다. GDAL의 요청은 `PoliteClient`를 거치지 않으므로 실행 요약의 요청 수에 들어가지 않는다.
"""

import hashlib
import math
import os
import shutil
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path, PurePosixPath
from typing import Any, Final, Literal
from urllib.parse import urlsplit

import numpy as np
import rasterio
import rasterio.errors
import shapely
from numpy.typing import NDArray
from pydantic import JsonValue
from pyproj import Transformer
from rasterio._err import CPLE_BaseError  # 일부 GDAL 오류는 RasterioError가 아니다
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.windows import Window
from shapely.geometry.base import BaseGeometry

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import QualityCheck, has_failure, make_check
from chigis.geo.crs import ANALYSIS_CRS
from chigis.geo.errors import InputDataError
from chigis.geo.vectors import read_boundary
from chigis.ingest import remote_raster
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import (
    FetchError,
    InvalidDownloadError,
    PrerequisiteError,
    QualityFailedError,
)
from chigis.ingest.files import describe_output_file, part_path, remove_part_files, write_manifest
from chigis.ingest.osm_gyeongju import BOUNDARY_OUTPUT
from chigis.ingest.osm_model import OSM_ID
from chigis.ingest.remote_raster import gdal_messages, gdal_path, read_failure

AEF_ID: Final = "aef_embeddings_2021"
OUTPUT_NAME: Final = "embeddings.tif"
BLOCKS_DIRNAME: Final = "blocks"
YEAR: Final = 2021
EMBEDDING_CRS: Final = "EPSG:32652"
EMBEDDING_EPSG: Final = 32652
PIXEL_M: Final = 10
BAND_COUNT: Final = 64
NODATA: Final = -128
BAND_NAMES: Final = tuple(f"A{number:02d}" for number in range(BAND_COUNT))
MARGIN_M: Final = 700
SOURCE_BLOCK: int = 1024  # 원본의 블록 크기(화소). 시험에서는 작게 바꾼다.
OUTPUT_TILE: Final = 512

_BASE: Final = (
    "https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop/tge-labs/aef/v1/annual/"
    "2021/52N"
)
LABEL: Final = "AlphaEarth Foundations(Source Cooperative)"
LICENSE: Final = "CC BY 4.0"
ATTRIBUTION: Final = (
    "The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google "
    "DeepMind."
)
SOURCE_PAGE: Final = "https://source.coop/tge-labs/aef"
# 경계 안 화소 가운데 값이 있는 비율. 이보다 낮으면 경고, 더 낮으면 실패다.
COVERAGE_WARN: Final = 0.99
COVERAGE_FAIL: Final = 0.90

# GDAL의 블록 캐시 상한(바이트). rasterio는 이 값을 정수 바이트로 받으며 프로세스 전체에 적용한다.
_CACHE_BYTES: Final = 256 * 1024 * 1024
# 공용 설정은 `.tif`만 허용하므로 이 수집에만 따로 쓴다.
GDAL_OPTIONS: Final[dict[str, str | int]] = {
    **remote_raster.GDAL_OPTIONS,
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tiff",
    # 요청을 한 번에 하나만 보낸다(기본값은 여러 범위를 동시에 요청하고 HTTP/2로 겹쳐 보낸다).
    "GDAL_HTTP_MULTIRANGE": "SERIAL",
    "GDAL_HTTP_MULTIPLEX": "NO",
    "GDAL_NUM_THREADS": "1",
    "GDAL_CACHEMAX": _CACHE_BYTES,
}
_WRITE_OPTIONS: Final = {"GDAL_CACHEMAX": _CACHE_BYTES}
# 화소 경계에 정확히 놓인 값이 실수 오차로 한 화소 밀리지 않게 한다.
_SLACK: Final = 1e-6

BoolArray = NDArray[np.bool_]
FloatArray = NDArray[np.float64]


# --- 좌표계 --------------------------------------------------------------------------------------
# EPSG:32652는 이 자료만 쓰므로 그 변환은 여기에만 둔다.


@lru_cache(maxsize=1)
def _from_analysis() -> Transformer:
    return Transformer.from_crs(ANALYSIS_CRS, EMBEDDING_CRS, always_xy=True)


@lru_cache(maxsize=1)
def _to_analysis() -> Transformer:
    return Transformer.from_crs(EMBEDDING_CRS, ANALYSIS_CRS, always_xy=True)


def analysis_to_embedding(x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray]:
    """EPSG:5179 좌표를 EPSG:32652로 바꾼다."""
    east, north = _from_analysis().transform(x, y)
    return np.asarray(east, dtype=np.float64), np.asarray(north, dtype=np.float64)


def embedding_to_analysis(x: FloatArray, y: FloatArray) -> tuple[FloatArray, FloatArray]:
    """EPSG:32652 좌표를 EPSG:5179로 바꾼다."""
    east, north = _to_analysis().transform(x, y)
    return np.asarray(east, dtype=np.float64), np.asarray(north, dtype=np.float64)


def geometry_to_embedding(geometry: BaseGeometry) -> BaseGeometry:
    """EPSG:5179 도형의 꼭짓점을 EPSG:32652로 바꾼 도형."""

    def move(points: FloatArray) -> FloatArray:
        return np.column_stack(analysis_to_embedding(points[:, 0], points[:, 1]))

    moved: BaseGeometry = shapely.transform(geometry, move)
    return moved


# --- 범위와 블록 ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Grid:
    """북쪽이 위인 저장 격자(EPSG:32652, 10m). (west, north)가 왼쪽 위 모서리다."""

    west: float
    north: float
    width: int
    height: int

    @property
    def south(self) -> float:
        return self.north - self.height * PIXEL_M

    @property
    def east(self) -> float:
        return self.west + self.width * PIXEL_M

    @property
    def transform(self) -> Affine:
        return Affine(PIXEL_M, 0.0, self.west, 0.0, -PIXEL_M, self.north)


def window_over(boundary: BaseGeometry) -> Grid:
    """경계(EPSG:5179)의 범위를 EPSG:32652에서 700m 넓혀 10m 화소 격자에 바깥쪽으로 맞춘다."""
    west, south, east, north = geometry_to_embedding(boundary).bounds
    col0 = math.floor((west - MARGIN_M) / PIXEL_M + _SLACK)
    col1 = math.ceil((east + MARGIN_M) / PIXEL_M - _SLACK)
    row0 = math.floor((south - MARGIN_M) / PIXEL_M + _SLACK)
    row1 = math.ceil((north + MARGIN_M) / PIXEL_M - _SLACK)
    return Grid(float(col0 * PIXEL_M), float(row1 * PIXEL_M), col1 - col0, row1 - row0)


@dataclass(frozen=True)
class Tile:
    """원본 타일의 위치. 파일의 0행이 남쪽 끝 `south`이고 행 번호가 늘수록 북쪽이다."""

    source: str
    west: float
    south: float
    width: int
    height: int


@dataclass(frozen=True)
class Unit:
    """타일에서 한 번에 받는 조각. 원본 블록 하나와 저장 범위가 겹치는 부분이다."""

    source: str
    col: int  # 타일 파일 안의 첫 열
    row: int  # 타일 파일 안의 첫 행(남쪽부터 센다)
    width: int
    height: int
    out_col: int  # 저장 격자 안의 첫 열
    out_row: int  # 저장 격자 안의 첫 행(북쪽부터 센다)

    @property
    def name(self) -> str:
        stem = PurePosixPath(urlsplit(self.source).path).stem
        return f"{stem}_c{self.col}_r{self.row}_{self.width}x{self.height}.npy"

    @property
    def target(self) -> tuple[slice, slice]:
        return (
            slice(self.out_row, self.out_row + self.height),
            slice(self.out_col, self.out_col + self.width),
        )


def units_of(tile: Tile, grid: Grid) -> list[Unit]:
    """타일 가운데 저장 격자와 겹치는 부분을 원본 블록 경계로 나눈 조각(남서쪽부터)."""
    # 저장 격자의 왼쪽 끝과 남쪽 끝이 타일 파일의 몇 번째 열·행인지
    col_west = round((grid.west - tile.west) / PIXEL_M)
    row_south = round((grid.south - tile.south) / PIXEL_M)
    col_lo, col_hi = max(0, col_west), min(tile.width, col_west + grid.width)
    row_lo, row_hi = max(0, row_south), min(tile.height, row_south + grid.height)
    if col_lo >= col_hi or row_lo >= row_hi:
        return []
    units: list[Unit] = []
    for block_row in range(row_lo // SOURCE_BLOCK, (row_hi - 1) // SOURCE_BLOCK + 1):
        bottom = max(row_lo, block_row * SOURCE_BLOCK)
        top = min(row_hi, (block_row + 1) * SOURCE_BLOCK)
        for block_col in range(col_lo // SOURCE_BLOCK, (col_hi - 1) // SOURCE_BLOCK + 1):
            left = max(col_lo, block_col * SOURCE_BLOCK)
            right = min(col_hi, (block_col + 1) * SOURCE_BLOCK)
            units.append(
                Unit(
                    tile.source,
                    col=left,
                    row=bottom,
                    width=right - left,
                    height=top - bottom,
                    out_col=left - col_west,
                    out_row=grid.height - (top - row_south),
                )
            )
    return units


# --- 원본 타일 -----------------------------------------------------------------------------------


def _guarded[T](action: Callable[[], T], source: str, messages: list[str]) -> T:
    """원격 읽기의 오류를 수집 오류로 바꾼다. 403·429는 `SourceRefusedError`다."""
    try:
        return action()
    except (rasterio.errors.RasterioError, CPLE_BaseError, OSError) as exc:
        raise read_failure(exc, messages, source, LABEL) from exc


def _on_grid(value: float) -> bool:
    return abs(value / PIXEL_M - round(value / PIXEL_M)) <= _SLACK


def _tile_of(dataset: Any, source: str) -> Tile:
    """형식을 확인하고 타일의 위치를 읽는다. 하나라도 다르면 `InvalidDownloadError`."""
    transform = dataset.transform
    problems = [
        message
        for message, wrong in (
            (
                f"좌표계가 {EMBEDDING_CRS}이 아닙니다",
                dataset.crs is None or dataset.crs.to_epsg() != EMBEDDING_EPSG,
            ),
            (f"밴드가 {dataset.count}개입니다", dataset.count != BAND_COUNT),
            ("값 형식이 int8이 아닙니다", set(dataset.dtypes) != {"int8"}),
            (f"자료 없음 값이 {NODATA}이 아닙니다", set(dataset.nodatavals) != {NODATA}),
            ("밴드 이름이 A00–A63이 아닙니다", tuple(dataset.descriptions) != BAND_NAMES),
            (
                "10m 화소가 남쪽에서 북쪽으로 놓인 격자가 아닙니다",
                (transform.a, transform.b, transform.d, transform.e) != (PIXEL_M, 0, 0, PIXEL_M),
            ),
            (
                "화소 모서리가 10m 배수가 아닙니다",
                not (_on_grid(transform.c) and _on_grid(transform.f)),
            ),
        )
        if wrong
    ]
    if problems:
        raise InvalidDownloadError(f"{LABEL} 타일의 {', '.join(problems)}: {source}")
    return Tile(source, transform.c, transform.f, dataset.width, dataset.height)


@contextmanager
def _opened(sources: Sequence[str], messages: list[str]) -> Iterator[dict[str, Any]]:
    """타일을 차례로 연다(머리글만 읽는다)."""
    datasets: dict[str, Any] = {}
    try:
        for source in sources:
            datasets[source] = _guarded(partial(rasterio.open, gdal_path(source)), source, messages)
        yield datasets
    finally:
        for dataset in datasets.values():
            dataset.close()


def _check_covered(units: Sequence[Unit], grid: Grid) -> None:
    covered = np.zeros((grid.height, grid.width), dtype=np.bool_)
    for unit in units:
        covered[unit.target] = True
    if not covered.all():
        missing = int(covered.size - np.count_nonzero(covered))
        raise InvalidDownloadError(
            f"{LABEL} 타일이 필요한 범위를 모두 덮지 않습니다({missing:,}화소)."
        )


# --- 블록 받기 -----------------------------------------------------------------------------------


def _is_cached(path: Path, unit: Unit) -> bool:
    """온전히 받아 둔 조각인지. 크기가 모자라거나 형식이 다르면 아니다."""
    if not path.is_file():
        return False
    try:
        array = np.load(path, mmap_mode="r", allow_pickle=False)
    except (ValueError, OSError, EOFError):
        return False
    return bool(array.shape == (BAND_COUNT, unit.height, unit.width) and array.dtype == np.int8)


def _save_unit(path: Path, data: NDArray[np.int8]) -> None:
    part = part_path(path)
    try:
        with part.open("wb") as stream:
            np.save(stream, data, allow_pickle=False)
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def _download(
    ctx: FetchContext,
    units: Sequence[Unit],
    datasets: dict[str, Any],
    folder: Path,
    messages: list[str],
) -> int:
    """받아 두지 않은 조각만 하나씩 받는다. 받은 수를 돌려준다."""
    missing = [unit for unit in units if not _is_cached(folder / unit.name, unit)]
    if kept := len(units) - len(missing):
        ctx.reporter.info(f"받아 둔 블록 {kept}/{len(units)}개는 다시 요청하지 않습니다.")
    folder.mkdir(parents=True, exist_ok=True)
    for number, unit in enumerate(missing, start=len(units) - len(missing) + 1):
        started = time.perf_counter()
        window = Window(unit.col, unit.row, unit.width, unit.height)
        data = _guarded(partial(datasets[unit.source].read, window=window), unit.source, messages)
        _save_unit(folder / unit.name, data)
        ctx.stats.saved_files += 1
        ctx.reporter.info(
            f"블록 {number}/{len(units)} 받음({data.nbytes / 1e6:.0f}MB, "
            f"{time.perf_counter() - started:.0f}초)"
        )
    return len(missing)


# --- 조립 ----------------------------------------------------------------------------------------


def _profile(grid: Grid) -> dict[str, Any]:
    return {
        "driver": "GTiff",
        "width": grid.width,
        "height": grid.height,
        "count": BAND_COUNT,
        "dtype": "int8",
        "crs": EMBEDDING_CRS,
        "transform": grid.transform,
        "nodata": NODATA,
        "tiled": True,
        "blockxsize": OUTPUT_TILE,
        "blockysize": OUTPUT_TILE,
        "interleave": "band",
        "compress": "zstd",
        "BIGTIFF": "IF_SAFER",
    }


def _assemble(
    ctx: FetchContext, target: Path, units: Sequence[Unit], folder: Path, grid: Grid
) -> tuple[BoolArray, int]:
    """받아 둔 조각을 밴드 하나씩 붙이고 행을 뒤집어 쓴다.

    돌려주는 값은 첫 밴드에서 자료가 없는 화소와, 그 표시가 다른 밴드와 어긋나는 화소 수다.
    """
    first: BoolArray | None = None
    uneven = np.zeros((grid.height, grid.width), dtype=np.bool_)
    with rasterio.Env(**_WRITE_OPTIONS), rasterio.open(target, "w", **_profile(grid)) as output:
        for index, name in enumerate(BAND_NAMES):
            output.set_band_description(index + 1, name)
        for index in range(BAND_COUNT):
            band = np.full((grid.height, grid.width), NODATA, dtype=np.int8)
            for unit in units:
                data = np.load(folder / unit.name, mmap_mode="r", allow_pickle=False)
                band[unit.target] = data[index, ::-1, :]
                del data
            empty = band == NODATA
            if first is None:
                first = empty
            else:
                uneven |= empty != first
            output.write(band, index + 1)
            if (index + 1) % 16 == 0:
                ctx.reporter.info(f"밴드 {index + 1}/{BAND_COUNT} 저장")
    if first is None:  # BAND_COUNT가 0이 아니므로 여기 오지 않는다.
        raise FetchError("저장할 밴드가 없습니다.")
    return first, int(np.count_nonzero(uneven))


# --- 품질 검사 -----------------------------------------------------------------------------------


def _format_checks(tiles: Sequence[Tile]) -> list[QualityCheck]:
    """저장하기 전에 확인해 어긋나면 멈추므로 여기서는 통과만 남는다."""
    return [
        make_check("crs", "pass", EMBEDDING_CRS, EMBEDDING_CRS, "타일의 좌표계가 맞습니다."),
        make_check(
            "format",
            "pass",
            {"bands": BAND_COUNT, "dtype": "int8", "nodata": NODATA, "resolution_m": PIXEL_M},
            "int8 64밴드, 자료 없음 -128, 10m, 남쪽에서 북쪽으로 놓인 행",
            "타일의 형식이 맞습니다.",
        ),
        make_check(
            "tile_grid",
            "pass",
            [[tile.west, tile.south] for tile in tiles],
            "모든 타일의 화소 모서리가 10m 배수",
            "타일의 화소 격자가 서로 맞습니다.",
        ),
    ]


def _nodata_check(uneven: int) -> QualityCheck:
    return make_check(
        "nodata_consistency",
        "pass" if uneven == 0 else "fail",
        uneven,
        0,
        "자료 없음이 64밴드에서 같은 화소입니다."
        if uneven == 0
        else "밴드마다 자료 없음이 다른 화소가 있습니다.",
    )


def _coverage_check(share: float) -> QualityCheck:
    status: Literal["pass", "warn", "fail"]
    if share < COVERAGE_FAIL:
        status, message = "fail", "경계 안에 값이 없는 화소가 너무 많습니다."
    elif share < COVERAGE_WARN:
        status, message = "warn", "경계 안에 값이 없는 화소가 있습니다(바다 등)."
    else:
        status, message = "pass", "경계 안 화소에 값이 있습니다."
    return make_check(
        "coverage",
        status,
        round(share, 6),
        f"{COVERAGE_WARN:.0%} 이상(실패는 {COVERAGE_FAIL:.0%} 미만)",
        message,
    )


def covered_share(boundary: BaseGeometry, grid: Grid, empty: BoolArray) -> float:
    """중심이 경계 안에 있는 화소 가운데 값이 있는 비율."""
    inside = rasterize(
        [(geometry_to_embedding(boundary), 1)],
        out_shape=(grid.height, grid.width),
        transform=grid.transform,
        fill=0,
        dtype="uint8",
        all_touched=False,
    ).astype(np.bool_)
    total = int(np.count_nonzero(inside))
    if total == 0:
        return 0.0
    return float(1.0 - np.count_nonzero(inside & empty) / total)


# --- 수집 ----------------------------------------------------------------------------------------


def tile_urls() -> tuple[str, ...]:
    """지금 도시의 경계에 걸치는 타일 주소(서쪽부터). 시험에서 바꾼다."""
    return tuple(f"{_BASE}/{name}" for name in region.current().tiles.aef)


def _read_boundary(ctx: FetchContext) -> BaseGeometry:
    path = ctx.raw_dir(OSM_ID) / BOUNDARY_OUTPUT
    advice = f"먼저 `chigis fetch --only {OSM_ID}`를 실행하세요."
    city = region.current().names.ko
    if not path.is_file():
        raise PrerequisiteError(f"{city} 경계({OSM_ID})가 없습니다: {path}. {advice}")
    try:
        return read_boundary(path)
    except InputDataError as exc:
        raise PrerequisiteError(f"{city} 경계({OSM_ID})를 쓸 수 없습니다. {exc} {advice}") from exc


def _inputs(grid: Grid) -> dict[str, str]:
    """바뀌면 다시 만들어야 하는 것: 저장 범위와 타일 주소."""
    return {
        "window": f"{grid.west:.0f},{grid.south:.0f},{grid.east:.0f},{grid.north:.0f}",
        "tiles": hashlib.sha256("\n".join(tile_urls()).encode("utf-8")).hexdigest(),
    }


_NOTES: Final = (
    "위험도·신뢰도·불확실성 계산에 쓰지 않는 비교용 자료다.",
    "원본 타일의 화소 격자를 그대로 잘라 행만 뒤집었다(다시 표본화하지 않음). 값은 int8 원본 "
    "그대로이며 되돌리는 식은 sign(v)·(v/127.5)²다.",
    "2021년의 모습이다. 여러 위성 자료로 학습한 모델이 만든 값이라 64개 값의 뜻을 하나씩 설명할 수 "
    "없다.",
)


def _manifest(
    ctx: FetchContext,
    grid: Grid,
    checks: list[QualityCheck],
    share: float,
) -> Manifest:
    details: dict[str, JsonValue] = {
        "tiles": list(tile_urls()),
        "crs": EMBEDDING_CRS,
        "window_bounds": [grid.west, grid.south, grid.east, grid.north],
        "resolution_m": PIXEL_M,
        "width": grid.width,
        "height": grid.height,
        "bands": BAND_COUNT,
        "nodata": NODATA,
        "year": YEAR,
        "city_pixels_with_value": round(share, 6),
        "license": LICENSE,
        "attribution": [ATTRIBUTION],
        "source_page": SOURCE_PAGE,
        "read_method": "gdal /vsicurl/ (필요한 블록만, 한 번에 하나씩)",
    }
    pixels = grid.width * grid.height
    return Manifest(
        manifest_version=1,
        dataset_id=AEF_ID,
        retrieved_at=ctx.client.now(),
        record_count=pixels,
        counts={"pixels": pixels, "bands": BAND_COUNT},
        files=[describe_output_file(ctx.raw_dir(AEF_ID), OUTPUT_NAME)],
        inputs=_inputs(grid),
        quality=checks,
        notes=list(_NOTES),
        details=details,
        tool_version=ctx.tool_version,
    )


def _write(
    ctx: FetchContext,
    folder: Path,
    units: Sequence[Unit],
    grid: Grid,
    tiles: Sequence[Tile],
    boundary: BaseGeometry,
) -> tuple[list[QualityCheck], float]:
    """조각을 붙여 임시 파일에 쓰고, 검사를 통과하면 바꿔 넣는다.

    돌려주는 값은 품질 검사 결과와 경계 안 화소 가운데 값이 있는 비율이다. 실패하면 임시 파일만
    지우고 받아 둔 조각은 남긴다.
    """
    target = folder / OUTPUT_NAME
    part = part_path(target)
    try:
        empty, uneven = _assemble(ctx, part, units, folder / BLOCKS_DIRNAME, grid)
        share = covered_share(boundary, grid, empty)
        checks = [*_format_checks(tiles), _nodata_check(uneven), _coverage_check(share)]
        if has_failure(checks):
            raise QualityFailedError(AEF_ID, checks)
        os.replace(part, target)
    except (rasterio.errors.RasterioError, CPLE_BaseError) as exc:
        reason = f"{type(exc).__name__}: {exc}"
        raise FetchError(f"임베딩 파일을 저장하지 못했습니다({reason}).") from exc
    finally:
        part.unlink(missing_ok=True)
    return checks, share


def fetch_aef(ctx: FetchContext) -> DatasetOutcome:
    boundary = _read_boundary(ctx)
    grid = window_over(boundary)
    folder = ctx.raw_dir(AEF_ID)
    previous = ctx.previous_manifest(AEF_ID)
    if (
        not ctx.force
        and previous is not None
        and previous.inputs == _inputs(grid)
        and not changed_files(previous, folder)
    ):
        ctx.reporter.info(f"{AEF_ID}: 이미 받아 둔 자료입니다. 다시 읽지 않습니다.")
        return make_outcome(AEF_ID, "skipped", previous.record_count, previous.quality)
    if folder.is_dir():
        for leftover in remove_part_files(folder):
            ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    if ctx.force:
        shutil.rmtree(folder / BLOCKS_DIRNAME, ignore_errors=True)
    ctx.reporter.info(
        f"{AEF_ID}: {LABEL}의 타일에서 {grid.width}×{grid.height} 화소, {BAND_COUNT}밴드를 블록 "
        "단위로 읽습니다. GDAL이 직접 요청하므로 실행 요약의 '요청 N건'에는 들어가지 않습니다."
    )
    with (
        gdal_messages() as messages,
        rasterio.Env(**GDAL_OPTIONS),
        _opened(tile_urls(), messages) as datasets,
    ):
        tiles = [_tile_of(dataset, source) for source, dataset in datasets.items()]
        units = [unit for tile in tiles for unit in units_of(tile, grid)]
        _check_covered(units, grid)
        downloaded = _download(ctx, units, datasets, folder / BLOCKS_DIRNAME, messages)
    checks, share = _write(ctx, folder, units, grid, tiles, boundary)
    write_manifest(folder / MANIFEST_FILENAME, _manifest(ctx, grid, checks, share))
    ctx.stats.saved_files += 1
    try:
        shutil.rmtree(folder / BLOCKS_DIRNAME)
        ctx.stats.saved_files -= downloaded  # 지운 조각은 저장한 파일로 세지 않는다
    except OSError as error:
        ctx.reporter.warn(f"받은 블록 폴더를 지우지 못했습니다(지워도 됩니다): {error}")
    state: Literal["fetched", "rebuilt"] = "fetched" if downloaded else "rebuilt"
    return make_outcome(AEF_ID, state, grid.width * grid.height, checks)

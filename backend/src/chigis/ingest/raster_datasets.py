"""표고(`cop_dem_glo30`)와 토지피복(`esa_worldcover_2021`).

공개 COG 타일 전체를 받지 않고, 도시 경계의 경위도 범위에 0.05°를 더한 부분만 GDAL의
`/vsicurl/`로 읽어 GeoTIFF 하나로 저장한다. 범위를 경계에서 계산하므로 `osm_gyeongju`가 먼저
있어야 한다. 원본 화소 격자를 그대로 잘라 옮기며 다시 표본화하지 않는다. GDAL이 보내는 요청은
`PoliteClient`를 거치지 않으므로 실행 요약의 요청 수에 들어가지 않는다. 연도별 시가지
(`chigis.ingest.settlement`)도 같은 흐름을 쓴다.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import rasterio
import shapely
from pydantic import JsonValue
from shapely.geometry.base import BaseGeometry

from chigis import region
from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, changed_files
from chigis.catalog.quality import QualityCheck, has_failure
from chigis.catalog.quality_raster import run_dem_checks, run_landcover_checks
from chigis.geo.crs import EXCHANGE_CRS, analysis_to_lonlat_array
from chigis.geo.errors import InputDataError
from chigis.geo.features import WORK_MARGIN_M
from chigis.geo.grid import GridExtent, GridSpec
from chigis.geo.vectors import read_boundary
from chigis.ingest.context import DatasetOutcome, FetchContext, make_outcome
from chigis.ingest.errors import PrerequisiteError, QualityFailedError
from chigis.ingest.files import (
    describe_output_file,
    part_path,
    remove_part_files,
    write_manifest,
)
from chigis.ingest.osm_gyeongju import BOUNDARY_OUTPUT
from chigis.ingest.osm_model import OSM_ID
from chigis.ingest.remote_raster import Bounds, Mosaic, read_mosaic

DEM_ID: Final = "cop_dem_glo30"
LANDCOVER_ID: Final = "esa_worldcover_2021"
DEM_OUTPUT: Final = "dem.tif"
LANDCOVER_OUTPUT: Final = "landcover.tif"

_DEM_BASE: Final = "https://copernicus-dem-30m.s3.amazonaws.com"
_LANDCOVER_BASE: Final = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"


def _dem_tile(lat: int, lon: int) -> str:
    name = f"Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM"
    return f"{_DEM_BASE}/{name}/{name}.tif"


def dem_tiles() -> tuple[str, ...]:
    """지금 도시의 경계에 걸치는 표고(1°) 타일. 시험에서 바꾼다."""
    tiles = region.current().tiles
    return tuple(_dem_tile(lat, lon) for lat in tiles.dem_latitudes for lon in tiles.dem_longitudes)


def landcover_tiles() -> tuple[str, ...]:
    """지금 도시의 경계에 걸치는 토지피복(3°) 타일. 시험에서 바꾼다."""
    tiles = region.current().tiles
    return tuple(
        f"{_LANDCOVER_BASE}/ESA_WorldCover_10m_2021_v200_N{lat:02d}E{lon:03d}_Map.tif"
        for lat in tiles.landcover_latitudes
        for lon in tiles.landcover_longitudes
    )


MARGIN_DEG: Final = 0.05
DEM_STEP: Final = 1.0 / 3600.0  # 1초(위도 50° 아래의 GLO-30 화소)
LANDCOVER_STEP: Final = 1.0 / 12000.0  # WorldCover 10m 화소
_EDGE_POINTS: Final = 201

Checker = Callable[[Mosaic, Bounds, Bounds], list[QualityCheck]]


@dataclass(frozen=True)
class RasterProduct:
    dataset_id: str
    label: str
    output: str
    tiles: tuple[str, ...]
    step: float
    dtype: str
    fill: float
    nodata: float | None
    check: Checker
    license: str
    attribution: tuple[str, ...]
    notes: tuple[str, ...]
    keep_first: bool = False
    """타일이 겹치는 화소에서 앞 타일의 값을 남긴다(`read_mosaic`)."""


def _check_dem(mosaic: Mosaic, requested: Bounds, required: Bounds) -> list[QualityCheck]:
    return run_dem_checks(
        mosaic.data, mosaic.covered, mosaic.transform, requested=requested, required=required
    )


def _check_landcover(mosaic: Mosaic, requested: Bounds, required: Bounds) -> list[QualityCheck]:
    return run_landcover_checks(mosaic.data, mosaic.covered, mosaic.transform, requested=requested)


def _dem_product() -> RasterProduct:
    return RasterProduct(
        dataset_id=DEM_ID,
        label="Copernicus DEM(S3)",
        output=DEM_OUTPUT,
        tiles=dem_tiles(),
        step=DEM_STEP,
        dtype="float32",
        fill=np.nan,
        nodata=None,
        check=_check_dem,
        license="Copernicus WorldDEM-30 이용 조건(고지 필수)",
        attribution=(
            "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and "
            "Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all "
            "rights reserved",
            "The organisations in charge of the Copernicus programme by law or by delegation do "
            "not incur any liability for any use of the Copernicus WorldDEM-30",
        ),
        notes=(
            "지표면이 아니라 나무와 건물의 높이를 포함한 표면 모형(DSM)이다. 산림과 도심에서 "
            "실제 지면보다 높게 나온다.",
            "원본 타일의 화소 격자를 그대로 잘라 옮겼다(다시 표본화하지 않음).",
        ),
    )


def _landcover_product() -> RasterProduct:
    return RasterProduct(
        dataset_id=LANDCOVER_ID,
        label="ESA WorldCover(S3)",
        output=LANDCOVER_OUTPUT,
        tiles=landcover_tiles(),
        step=LANDCOVER_STEP,
        dtype="uint8",
        fill=0,
        nodata=0,
        check=_check_landcover,
        license="CC BY 4.0",
        attribution=(
            "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) "
            "processed by ESA WorldCover consortium",
        ),
        notes=(
            "2021년 기준이라 그 뒤의 개발은 반영되지 않는다.",
            "원본 타일의 화소 격자를 그대로 잘라 옮겼다(다시 표본화하지 않음).",
        ),
    )


def read_city_boundary(ctx: FetchContext) -> BaseGeometry:
    """OSM 시 경계(EPSG:5179). 없거나 쓸 수 없으면 받을 명령을 알려 주는 PrerequisiteError."""
    path = ctx.raw_dir(OSM_ID) / BOUNDARY_OUTPUT
    advice = f"먼저 `chigis fetch --only {OSM_ID}`를 실행하세요."
    city = region.current().names.ko
    if not path.is_file():
        raise PrerequisiteError(f"{city} 경계({OSM_ID})가 없습니다: {path}. {advice}")
    try:
        return read_boundary(path)
    except InputDataError as exc:
        raise PrerequisiteError(f"{city} 경계({OSM_ID})를 쓸 수 없습니다. {exc} {advice}") from exc


def _lonlat_bounds(boundary: BaseGeometry) -> Bounds:
    coordinates = shapely.get_coordinates(boundary)
    lon, lat = analysis_to_lonlat_array(coordinates[:, 0], coordinates[:, 1])
    return float(lon.min()), float(lat.min()), float(lon.max()), float(lat.max())


def _requested_bounds(boundary: BaseGeometry) -> Bounds:
    west, south, east, north = (round(value, 6) for value in _lonlat_bounds(boundary))
    return (
        round(west - MARGIN_DEG, 6),
        round(south - MARGIN_DEG, 6),
        round(east + MARGIN_DEG, 6),
        round(north + MARGIN_DEG, 6),
    )


def _required_bounds(boundary: BaseGeometry) -> Bounds:
    """격자 계산이 표고를 읽는 범위(100m 격자 범위 + 3km)를 경위도로 바꾸고 화소 하나를 더한다."""
    bounds = boundary.bounds
    extent = GridExtent.covering(GridSpec(), bounds).expanded(WORK_MARGIN_M)
    eastings = np.linspace(extent.easting_min, extent.easting_max, _EDGE_POINTS)
    northings = np.linspace(extent.northing_min, extent.northing_max, _EDGE_POINTS)
    ones = np.ones(_EDGE_POINTS)
    east = np.concatenate(
        (eastings, eastings, ones * extent.easting_min, ones * extent.easting_max)
    )
    north = np.concatenate(
        (ones * extent.northing_min, ones * extent.northing_max, northings, northings)
    )
    lon, lat = analysis_to_lonlat_array(east, north)
    return (
        float(lon.min()) - DEM_STEP,
        float(lat.min()) - DEM_STEP,
        float(lon.max()) + DEM_STEP,
        float(lat.max()) + DEM_STEP,
    )


def _inputs(product: RasterProduct, requested: Bounds) -> dict[str, str]:
    """바뀌면 다시 읽어야 하는 것: 요청 범위와 타일 주소. 경계 파일의 해시는 쓰지 않는다.

    GeoPackage는 다시 만들 때마다 바이트가 달라지므로, 범위가 같으면 다시 읽지 않게 한다.
    """
    return {
        "requested_bounds": ",".join(f"{value:.6f}" for value in requested),
        "tiles": hashlib.sha256("\n".join(product.tiles).encode("utf-8")).hexdigest(),
    }


def _write_raster(path: Path, mosaic: Mosaic, product: RasterProduct) -> None:
    height, width = mosaic.data.shape
    profile: dict[str, object] = {
        "driver": "GTiff",
        "width": width,
        "height": height,
        "count": 1,
        "dtype": product.dtype,
        "crs": EXCHANGE_CRS,
        "transform": mosaic.transform,
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
        "compress": "deflate",
    }
    if product.nodata is not None:
        profile["nodata"] = product.nodata
    part = part_path(path)
    try:
        with rasterio.open(part, "w", **profile) as dataset:
            dataset.write(mosaic.data, 1)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def _manifest(
    ctx: FetchContext,
    product: RasterProduct,
    mosaic: Mosaic,
    checks: list[QualityCheck],
    requested: Bounds,
    required: Bounds,
) -> Manifest:
    height, width = mosaic.data.shape
    details: dict[str, JsonValue] = {
        "tiles": list(mosaic.tiles),
        "requested_bounds": [round(value, 6) for value in requested],
        "window_bounds": [round(value, 8) for value in mosaic.bounds],
        "required_bounds": [round(value, 6) for value in required],
        "resolution_deg": product.step,
        "width": width,
        "height": height,
        "license": product.license,
        "attribution": list(product.attribution),
        "read_method": "gdal /vsicurl/ (필요한 범위만)",
    }
    return Manifest(
        manifest_version=1,
        dataset_id=product.dataset_id,
        retrieved_at=ctx.client.now(),
        record_count=width * height,
        counts={"pixels": width * height},
        files=[describe_output_file(ctx.raw_dir(product.dataset_id), product.output)],
        inputs=_inputs(product, requested),
        quality=checks,
        notes=list(product.notes),
        details=details,
        tool_version=ctx.tool_version,
    )


def fetch_raster(ctx: FetchContext, product: RasterProduct) -> DatasetOutcome:
    boundary = read_city_boundary(ctx)
    requested = _requested_bounds(boundary)
    folder = ctx.raw_dir(product.dataset_id)
    previous = ctx.previous_manifest(product.dataset_id)
    if (
        not ctx.force
        and previous is not None
        and previous.inputs == _inputs(product, requested)
        and not changed_files(previous, folder)
    ):
        ctx.reporter.info(f"{product.dataset_id}: 이미 받아 둔 자료입니다. 다시 읽지 않습니다.")
        return make_outcome(product.dataset_id, "skipped", previous.record_count, previous.quality)
    if folder.is_dir():
        for leftover in remove_part_files(folder):
            ctx.reporter.info(f"끊긴 실행이 남긴 임시 파일을 지웠습니다: {leftover.name}")
    ctx.reporter.info(
        f"{product.dataset_id}: {product.label}의 타일에서 필요한 범위만 읽습니다. "
        "GDAL이 직접 요청하므로 실행 요약의 '요청 N건'에는 들어가지 않습니다."
    )
    mosaic = read_mosaic(
        product.tiles,
        requested,
        step=product.step,
        dtype=product.dtype,
        fill=product.fill,
        label=product.label,
        keep_first=product.keep_first,
    )
    required = _required_bounds(boundary)
    checks = product.check(mosaic, requested, required)
    if has_failure(checks):
        raise QualityFailedError(product.dataset_id, checks)
    folder.mkdir(parents=True, exist_ok=True)
    _write_raster(folder / product.output, mosaic, product)
    manifest = _manifest(ctx, product, mosaic, checks, requested, required)
    write_manifest(folder / MANIFEST_FILENAME, manifest)
    ctx.stats.saved_files += 1  # 뒤 데이터셋에서 거부당했을 때 '받은 N건' 안내에 들어간다.
    height, width = mosaic.data.shape
    return make_outcome(product.dataset_id, "fetched", width * height, checks)


def fetch_dem(ctx: FetchContext) -> DatasetOutcome:
    return fetch_raster(ctx, _dem_product())


def fetch_landcover(ctx: FetchContext) -> DatasetOutcome:
    return fetch_raster(ctx, _landcover_product())

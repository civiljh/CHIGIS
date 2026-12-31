"""연도별 시가지(`dlr_wsf_evolution`): WSF Evolution © DLR, CC BY 4.0.

화소 값은 그 화소가 시가지로 처음 잡힌 해(1985–2015)이고 0은 자료 없음이다. 표고처럼 타일 전체를
받지 않고 도시 경계의 경위도 범위에 0.05°를 더한 부분만 원본 화소 그대로 읽어 GeoTIFF 하나로
저장한다(`raster_datasets.fetch_raster`). 타일은 겹치며, 겹치는 화소는 먼저 적은 타일의 값을 쓰고
값이 다른 화소의 수를 검사에 남긴다. 분석에는 쓰지 않는다.
"""

from typing import Final

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry.base import BaseGeometry

from chigis import region
from chigis.catalog.quality import QualityCheck
from chigis.catalog.quality_settlement import run_settlement_checks
from chigis.geo.crs import analysis_to_lonlat_array
from chigis.ingest.context import DatasetOutcome, FetchContext
from chigis.ingest.raster_datasets import RasterProduct, fetch_raster, read_city_boundary
from chigis.ingest.remote_raster import Bounds, Mosaic

SETTLEMENT_ID: Final = "dlr_wsf_evolution"
SETTLEMENT_OUTPUT: Final = "settlement.tif"
_BASE: Final = "https://download.geoservice.dlr.de/WSF_EVO/files"
# 두 타일의 머리말에서 읽은 화소 크기(도)와 값 형식(2026-12-31). 다르면 거부한다.
WSF_STEP: Final = 0.00026949458523585647
WSF_DTYPE: Final = "int32"
# 제공 기관이 요구하는 출처 표기. 자료 목록(datasets.json)과 같아야 한다(시험이 확인한다).
ATTRIBUTION: Final = (
    "WSF Evolution © DLR (CC BY 4.0). Marconcini et al. (2021), Understanding Current Trends in "
    "Global Urbanisation – The World Settlement Footprint Suite, GI_Forum 2021(1), 33–38, "
    "https://doi.org/10.1553/giscience2021_01_s33"
)


def wsf_tiles() -> tuple[str, ...]:
    """지금 도시의 경계에 걸치는 타일. 겹치는 곳은 앞 타일의 값을 쓴다. 시험에서 바꾼다."""
    return tuple(f"{_BASE}/{name}/{name}.tif" for name in region.current().tiles.wsf_evolution)


def _to_lonlat(geometry: BaseGeometry) -> BaseGeometry:
    def convert(coordinates: NDArray[np.float64]) -> NDArray[np.float64]:
        lon, lat = analysis_to_lonlat_array(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((lon, lat))

    return shapely.transform(geometry, convert)


def fetch_settlement(ctx: FetchContext) -> DatasetOutcome:
    boundary = _to_lonlat(read_city_boundary(ctx))

    def check(mosaic: Mosaic, requested: Bounds, required: Bounds) -> list[QualityCheck]:
        return run_settlement_checks(
            mosaic.data,
            mosaic.covered,
            mosaic.transform,
            requested=requested,
            conflicts=mosaic.conflicts,
            boundary=boundary,
        )

    product = RasterProduct(
        dataset_id=SETTLEMENT_ID,
        label="WSF Evolution(DLR)",
        output=SETTLEMENT_OUTPUT,
        tiles=wsf_tiles(),
        step=WSF_STEP,
        dtype=WSF_DTYPE,
        fill=0,
        nodata=None,
        check=check,
        license="CC BY 4.0",
        attribution=(ATTRIBUTION,),
        notes=(
            "화소 값은 시가지로 처음 잡힌 해이고 0은 자료 없음이다.",
            "원본 타일의 화소 격자를 그대로 잘라 옮겼다(다시 표본화하지 않음). 타일이 겹치는 곳은 "
            "먼저 적은 타일의 값이다.",
        ),
        keep_first=True,
    )
    return fetch_raster(ctx, product)

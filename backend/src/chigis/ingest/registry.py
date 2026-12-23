"""수집할 수 있는 데이터셋의 목록. 데이터셋을 추가하면 여기에 순서대로 등록한다."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from chigis.ingest.context import DatasetOutcome, FetchContext
from chigis.ingest.khs_attributes import ATTRIBUTES_ID, fetch_attributes
from chigis.ingest.khs_boundary import BOUNDARY_ID, fetch_boundary
from chigis.ingest.osm_gyeongju import fetch_osm
from chigis.ingest.osm_model import OSM_ID
from chigis.ingest.raster_datasets import DEM_ID, LANDCOVER_ID, fetch_dem, fetch_landcover


@dataclass(frozen=True)
class IngestSpec:
    dataset_id: str
    fetch: Callable[[FetchContext], DatasetOutcome]


# 앞 데이터셋의 결과를 뒤 데이터셋이 쓰므로 이 순서대로 실행한다. 속성은 경계의 유산 코드를,
# OSM의 겹침 검사는 국가유산 경계를, 표고·토지피복은 OSM 경계의 범위를 쓴다.
REGISTRY: Final[tuple[IngestSpec, ...]] = (
    IngestSpec(BOUNDARY_ID, fetch_boundary),
    IngestSpec(ATTRIBUTES_ID, fetch_attributes),
    IngestSpec(OSM_ID, fetch_osm),
    IngestSpec(DEM_ID, fetch_dem),
    IngestSpec(LANDCOVER_ID, fetch_landcover),
)

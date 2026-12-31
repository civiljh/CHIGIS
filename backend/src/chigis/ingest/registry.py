"""수집할 수 있는 데이터셋의 목록. 데이터셋을 추가하면 여기에 순서대로 등록한다."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from chigis.address.snapshot_files import JUSO_ID, ROADS_ID, SBIZ_ID
from chigis.histmap.fetch import fetch_history
from chigis.histmap.texts import DATASET_ID as HISTORY_ID
from chigis.ingest.address_sources import fetch_buildings, fetch_juso, fetch_roads
from chigis.ingest.aef import AEF_ID, fetch_aef
from chigis.ingest.context import DatasetOutcome, FetchContext
from chigis.ingest.khs_attributes import ATTRIBUTES_ID, fetch_attributes
from chigis.ingest.khs_boundary import BOUNDARY_ID, fetch_boundary
from chigis.ingest.khs_criteria import CRITERIA_ID, fetch_criteria
from chigis.ingest.khs_descriptions import DESCRIPTIONS_ID, fetch_descriptions
from chigis.ingest.literature_papers import LITERATURE_ID, fetch_literature
from chigis.ingest.osm_gyeongju import fetch_osm
from chigis.ingest.osm_model import OSM_ID
from chigis.ingest.raster_datasets import DEM_ID, LANDCOVER_ID, fetch_dem, fetch_landcover
from chigis.ingest.settlement import SETTLEMENT_ID, fetch_settlement


@dataclass(frozen=True)
class IngestSpec:
    dataset_id: str
    fetch: Callable[[FetchContext], DatasetOutcome]
    optional: bool = False
    """`--only`로 이름을 지정할 때만 받는다(분석에 쓰지 않는 자료)."""


# 앞 데이터셋의 결과를 뒤 데이터셋이 쓰므로 이 순서대로 실행한다. 속성은 경계의 유산 코드를,
# OSM의 겹침 검사는 국가유산 경계를, 표고·토지피복·위성 임베딩은 OSM 경계의 범위를 쓴다. 과거 지도는
# 화면에 겹쳐 보는 용도이고 위성 임베딩은 모델 비교에만 써서 선택 항목이다. 주소 찾기의 세 자료는
# OSM 경계로 시 안인지 검사하며, 건물과 도로는 주소 목록과 견준다. 마지막 넷(시가지가 된 해,
# 설명문, 허용기준, 논문)은 선택 항목이며, OSM 경계의 범위와 속성의 목록, 국가유산 경계를 읽으므로
# 뒤에 둔다.
REGISTRY: Final[tuple[IngestSpec, ...]] = (
    IngestSpec(BOUNDARY_ID, fetch_boundary),
    IngestSpec(ATTRIBUTES_ID, fetch_attributes),
    IngestSpec(OSM_ID, fetch_osm),
    IngestSpec(DEM_ID, fetch_dem),
    IngestSpec(LANDCOVER_ID, fetch_landcover),
    IngestSpec(JUSO_ID, fetch_juso),
    IngestSpec(SBIZ_ID, fetch_buildings),
    IngestSpec(ROADS_ID, fetch_roads),
    IngestSpec(HISTORY_ID, fetch_history, optional=True),
    IngestSpec(AEF_ID, fetch_aef, optional=True),
    IngestSpec(SETTLEMENT_ID, fetch_settlement, optional=True),
    IngestSpec(DESCRIPTIONS_ID, fetch_descriptions, optional=True),
    IngestSpec(CRITERIA_ID, fetch_criteria, optional=True),
    IngestSpec(LITERATURE_ID, fetch_literature, optional=True),
)

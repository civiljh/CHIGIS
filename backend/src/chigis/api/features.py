"""후속 기능의 결과가 있는지 `GET /api/v1/features`. 화면은 이 답으로 링크를 보이거나 숨긴다.

결과 파일의 내용은 내주지 않는다. 그래서 결과가 없거나 깨져 있어도 언제나 200이다. `workflow`는
결과 파일이 없고 설정으로 정한다.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from chigis.api import embedding, georef, graph, laws, literature, oldmap, runs, terrain, timeline
from chigis.api.dependencies import get_settings
from chigis.config import Settings
from chigis.embedding.result import EmbeddingDocument
from chigis.georef.result import GeorefStore
from chigis.graph.result import GraphDocument
from chigis.laws.result import LawsDocument
from chigis.literature.result import LiteratureDocument
from chigis.oldmap.result import OldmapDocument
from chigis.ops.result import RunsDocument
from chigis.results import ResultStore, ResultUnavailableError
from chigis.results_tiles import TiledResultStore
from chigis.terrain.result import TerrainDocument
from chigis.timeline.result import TimelineDocument

FeatureStatus = Literal["available", "missing", "broken"]

router = APIRouter(tags=["features"])


class FeaturesResponse(BaseModel):
    """available은 결과를 읽었음, missing은 파일이 없음, broken은 파일은 있지만 쓸 수 없음.

    workflow는 `CHIGIS_WORKFLOW_DB`를 주었으면 available, 아니면 missing이다. 파일은 열지 않는다.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    georef: FeatureStatus
    graph: FeatureStatus
    oldmap: FeatureStatus
    embedding: FeatureStatus
    timeline: FeatureStatus
    terrain: FeatureStatus
    literature: FeatureStatus
    laws: FeatureStatus
    runs: FeatureStatus
    workflow: FeatureStatus


def _status[T: BaseModel](store: ResultStore[T]) -> FeatureStatus:
    try:
        document = store.current()
    except ResultUnavailableError:
        # 원인은 저장소가 로그에 남긴다.
        return "broken"
    return "missing" if document is None else "available"


@router.get("/features", response_model=FeaturesResponse)
def feature_statuses(
    georef_store: Annotated[GeorefStore, Depends(georef.get_store)],
    graph_store: Annotated[ResultStore[GraphDocument], Depends(graph.get_store)],
    oldmap_store: Annotated[ResultStore[OldmapDocument], Depends(oldmap.get_store)],
    embedding_store: Annotated[ResultStore[EmbeddingDocument], Depends(embedding.get_store)],
    timeline_store: Annotated[TiledResultStore[TimelineDocument], Depends(timeline.get_store)],
    terrain_store: Annotated[TiledResultStore[TerrainDocument], Depends(terrain.get_store)],
    literature_store: Annotated[ResultStore[LiteratureDocument], Depends(literature.get_store)],
    laws_store: Annotated[ResultStore[LawsDocument], Depends(laws.get_store)],
    runs_store: Annotated[ResultStore[RunsDocument], Depends(runs.get_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FeaturesResponse:
    """결과 문서(JSON)만 본다. 타일이 깨진 것은 타일 주소가 따로 503으로 알린다."""
    return FeaturesResponse(
        georef=_status(georef_store),
        graph=_status(graph_store),
        oldmap=_status(oldmap_store),
        embedding=_status(embedding_store),
        timeline=_status(timeline_store),
        terrain=_status(terrain_store),
        literature=_status(literature_store),
        laws=_status(laws_store),
        runs=_status(runs_store),
        workflow="missing" if settings.workflow_db is None else "available",
    )

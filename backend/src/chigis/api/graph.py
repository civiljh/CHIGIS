"""관계 그래프 `GET /api/v1/graph`.

후속 작업의 `python -m chigis.graph` 명령이 만드는 `data/graph/graph.json`을 읽으며
분석 결과와 상관없이 동작한다. 만들지 않았으면 available=false이고, 파일을 쓸 수 없으면
감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request

from chigis.graph.result import DIRNAME, DOCUMENT_NAME, GraphDocument
from chigis.results import ResultResponse, ResultStore, read_result, unavailable_responses

UNAVAILABLE_MESSAGE: Final = (
    "관계 그래프 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.graph 명령을 다시 실행하세요."
)

router = APIRouter(tags=["graph"])


def create_store(data_dir: Path) -> ResultStore[GraphDocument]:
    return ResultStore(data_dir / DIRNAME / DOCUMENT_NAME, GraphDocument, "관계 그래프")


def get_store(request: Request) -> ResultStore[GraphDocument]:
    store: ResultStore[GraphDocument] = request.app.state.graph_store
    return store


@router.get(
    "/graph",
    response_model=ResultResponse[GraphDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def graph_result(
    store: Annotated[ResultStore[GraphDocument], Depends(get_store)],
) -> ResultResponse[GraphDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[GraphDocument](available=document is not None, result=document)

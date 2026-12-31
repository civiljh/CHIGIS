"""분석 기록 `GET /api/v1/runs`.

`python -m chigis.ops`가 만드는 `data/runs/runs.json`을 읽으며 분석 결과와 상관없이 동작한다.
만들지 않았으면 available=false이고, 파일을 쓸 수 없으면 감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request

from chigis.ops.result import DIRNAME, DOCUMENT_NAME, RunsDocument
from chigis.results import ResultResponse, ResultStore, read_result, unavailable_responses

UNAVAILABLE_MESSAGE: Final = (
    "분석 기록 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.ops 명령을 다시 실행하세요."
)

router = APIRouter(tags=["runs"])


def create_store(data_dir: Path) -> ResultStore[RunsDocument]:
    return ResultStore(data_dir / DIRNAME / DOCUMENT_NAME, RunsDocument, "분석 기록")


def get_store(request: Request) -> ResultStore[RunsDocument]:
    store: ResultStore[RunsDocument] = request.app.state.runs_store
    return store


@router.get(
    "/runs",
    response_model=ResultResponse[RunsDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def runs_result(
    store: Annotated[ResultStore[RunsDocument], Depends(get_store)],
) -> ResultResponse[RunsDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[RunsDocument](available=document is not None, result=document)

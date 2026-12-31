"""문헌 검색 `GET /api/v1/literature`.

`python -m chigis.literature`가 만드는 `data/literature/literature.json`을 읽으며 분석 결과와
상관없이 동작한다. 만들지 않았으면 available=false이고, 파일을 쓸 수 없으면 감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request

from chigis.literature.result import DIRNAME, DOCUMENT_NAME, LiteratureDocument
from chigis.results import ResultResponse, ResultStore, read_result, unavailable_responses

UNAVAILABLE_MESSAGE: Final = (
    "문헌 검색 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.literature 명령을 다시 실행하세요."
)

router = APIRouter(tags=["literature"])


def create_store(data_dir: Path) -> ResultStore[LiteratureDocument]:
    return ResultStore(data_dir / DIRNAME / DOCUMENT_NAME, LiteratureDocument, "문헌 검색")


def get_store(request: Request) -> ResultStore[LiteratureDocument]:
    store: ResultStore[LiteratureDocument] = request.app.state.literature_store
    return store


@router.get(
    "/literature",
    response_model=ResultResponse[LiteratureDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def literature_result(
    store: Annotated[ResultStore[LiteratureDocument], Depends(get_store)],
) -> ResultResponse[LiteratureDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[LiteratureDocument](available=document is not None, result=document)

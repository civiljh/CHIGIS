"""법령과 규제 `GET /api/v1/laws`.

`python -m chigis.laws`가 만드는 `data/laws/laws.json`을 읽으며 분석 결과와 상관없이 동작한다.
만들지 않았으면 available=false이고, 파일을 쓸 수 없으면 감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request

from chigis.laws.result import DIRNAME, DOCUMENT_NAME, LawsDocument
from chigis.results import ResultResponse, ResultStore, read_result, unavailable_responses

UNAVAILABLE_MESSAGE: Final = (
    "법령과 규제 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.laws 명령을 다시 실행하세요."
)

router = APIRouter(tags=["laws"])


def create_store(data_dir: Path) -> ResultStore[LawsDocument]:
    return ResultStore(data_dir / DIRNAME / DOCUMENT_NAME, LawsDocument, "법령과 규제")


def get_store(request: Request) -> ResultStore[LawsDocument]:
    store: ResultStore[LawsDocument] = request.app.state.laws_store
    return store


@router.get(
    "/laws",
    response_model=ResultResponse[LawsDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def laws_result(
    store: Annotated[ResultStore[LawsDocument], Depends(get_store)],
) -> ResultResponse[LawsDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[LawsDocument](available=document is not None, result=document)

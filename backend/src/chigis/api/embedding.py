"""사전학습 모델 `GET /api/v1/embedding`.

후속 작업의 `python -m chigis.embedding` 명령이 만드는 `data/embedding/embedding.json`을 읽으며
분석 결과와 상관없이 동작한다. 만들지 않았으면 available=false이고, 파일을 쓸 수 없으면
감추지 않고 503이다.
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Request

from chigis.embedding.result import DIRNAME, DOCUMENT_NAME, EmbeddingDocument
from chigis.results import ResultResponse, ResultStore, read_result, unavailable_responses

UNAVAILABLE_MESSAGE: Final = (
    "사전학습 모델 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.embedding 명령을 다시 실행하세요."
)

router = APIRouter(tags=["embedding"])


def create_store(data_dir: Path) -> ResultStore[EmbeddingDocument]:
    return ResultStore(data_dir / DIRNAME / DOCUMENT_NAME, EmbeddingDocument, "사전학습 모델")


def get_store(request: Request) -> ResultStore[EmbeddingDocument]:
    store: ResultStore[EmbeddingDocument] = request.app.state.embedding_store
    return store


@router.get(
    "/embedding",
    response_model=ResultResponse[EmbeddingDocument],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def embedding_result(
    store: Annotated[ResultStore[EmbeddingDocument], Depends(get_store)],
) -> ResultResponse[EmbeddingDocument]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    return ResultResponse[EmbeddingDocument](available=document is not None, result=document)

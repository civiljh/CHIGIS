import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from chigis.api.dependencies import get_settings
from chigis.catalog.status import DatasetStatus, dataset_statuses
from chigis.catalog.store import CatalogError
from chigis.config import Settings
from chigis.errors import AppError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["data"])


class DatasetsResponse(BaseModel):
    datasets: list[DatasetStatus] = Field(
        description="카탈로그에 등록된 데이터셋과 수집 상태. 아직 받지 않은 항목도 포함한다"
    )


@router.get(
    "/datasets",
    summary="데이터 카탈로그와 수집 상태",
    description=(
        "출처·라이선스·좌표계 등 카탈로그 정보에 수집 결과(받은 시각, 건수, 품질 검사)를 붙여 "
        "돌려준다. 아직 받지 않은 데이터셋은 fetched=false이며 오류가 아니다."
    ),
)
def get_datasets(settings: Annotated[Settings, Depends(get_settings)]) -> DatasetsResponse:
    # 파일을 읽으므로 async가 아닌 일반 함수로 두어 이벤트 루프를 막지 않게 한다.
    try:
        statuses = dataset_statuses(settings.data_dir)
    except CatalogError as exc:
        logger.error("데이터 카탈로그를 읽을 수 없습니다: %s", exc)
        raise AppError("catalog_unavailable", "데이터 카탈로그를 읽을 수 없습니다.", 500) from exc
    return DatasetsResponse(datasets=statuses)

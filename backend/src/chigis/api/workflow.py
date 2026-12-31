"""행정 검토 업무 흐름 `/api/v1/workflow/…`(ADR-0018).

설정 `CHIGIS_WORKFLOW_DB`로 데이터베이스 파일을 정해 준 때만 켜진다.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/workflow", tags=["workflow"])

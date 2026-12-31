"""개발 대안 비교 `/api/v1/alternatives/…`(ADR-0019).

계산만 하고 저장하지 않는다. 계산 주소는 `chigis.api.limits`의 동시 계산 한도에 들어간다.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/alternatives", tags=["analysis"])

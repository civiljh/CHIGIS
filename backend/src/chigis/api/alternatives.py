"""개발 대안 비교 `/api/v1/alternatives/…`(ADR-0019). 계산은 `chigis.alternatives`가 한다.

계산만 하고 저장하지 않는다. 구역의 좌표와 이름은 로그에 남기지 않는다. 문장은 `Accept-Language`에
따라 영어로도 만든다. 계산 주소는 `chigis.api.limits`의 동시 계산 한도에 들어간다.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from chigis.alternatives.analyze import analyze_alternative
from chigis.alternatives.models import AlternativeAnalysis, AlternativeRequest
from chigis.api.analysis import ANALYSIS_RESPONSES, require_snapshot
from chigis.api.dependencies import get_analysis_store
from chigis.api.privacy import private_errors
from chigis.i18n.language import language_of
from chigis.store import AnalysisStore

router = APIRouter(prefix="/alternatives", tags=["analysis"], responses=ANALYSIS_RESPONSES)


# 계산이 길 수 있으므로 일반 함수로 두어 스레드에서 돌린다(다른 요청을 막지 않는다).
@router.post("/analyze", summary="개발 대안 분석")
def post_alternative_analysis(
    request: AlternativeRequest,
    http_request: Request,
    store: Annotated[AnalysisStore, Depends(get_analysis_store)],
) -> AlternativeAnalysis:
    snapshot = require_snapshot(store)
    now = datetime.now(UTC).replace(microsecond=0)
    with private_errors("대안 분석"):
        language = language_of(http_request.scope)
        return analyze_alternative(request, snapshot.zone_context, now, language)

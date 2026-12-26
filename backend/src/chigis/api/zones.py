"""개발 구역 분석 API (docs/API.md 6장). 계산은 `chigis.zone`이 한다.

구역의 좌표와 이름은 로그에 남기지 않는다. 문장은 `Accept-Language`에 따라 영어로도 만든다.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from chigis.api.analysis import ANALYSIS_RESPONSES, require_snapshot
from chigis.api.dependencies import get_analysis_store
from chigis.api.privacy import private_errors
from chigis.i18n.language import language_of
from chigis.store import AnalysisStore
from chigis.zone.analyze import analyze_zone
from chigis.zone.models import ZoneAnalysis, ZoneRequest

router = APIRouter(prefix="/zones", tags=["analysis"], responses=ANALYSIS_RESPONSES)


# 계산이 길 수 있으므로 일반 함수로 두어 스레드에서 돌린다(다른 요청을 막지 않는다).
@router.post("/analyze", summary="개발 구역 분석")
def post_zone_analysis(
    request: ZoneRequest,
    http_request: Request,
    store: Annotated[AnalysisStore, Depends(get_analysis_store)],
) -> ZoneAnalysis:
    snapshot = require_snapshot(store)
    now = datetime.now(UTC).replace(microsecond=0)
    with private_errors("구역 분석"):
        language = language_of(http_request.scope)
        return analyze_zone(request, snapshot.zone_context, now, language)

"""`GET /api/v1/heritage-names`: 분석 결과에 있는 유산의 코드 → 영어 이름 (ADR-0014).

타일처럼 코드만 담은 자료에 화면이 영어 이름을 붙일 때 쓴다. 영어 이름은 번역 표를 옮긴 참고용이며
공식 이름이 아니다. 표에 없는 유산은 넣지 않는다.
"""

from typing import Annotated, Final

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from chigis.api.analysis import ANALYSIS_RESPONSES, require_snapshot
from chigis.api.dependencies import get_analysis_store
from chigis.i18n.names import heritage_names
from chigis.store import AnalysisStore

NOTE: Final = "영어 이름은 참고용이며 공식 이름이 아닙니다."

router = APIRouter(tags=["analysis"], responses=ANALYSIS_RESPONSES)


class HeritageNames(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    names: dict[str, str] = Field(description="유산 코드 → 영어 이름")
    note: str = Field(description="영어 이름을 읽을 때의 주의. 요청한 언어로 보낸다.")


@router.get("/heritage-names", summary="유산의 영어 이름")
def get_heritage_names(
    store: Annotated[AnalysisStore, Depends(get_analysis_store)],
) -> HeritageNames:
    table = require_snapshot(store).zone_context.heritage
    english = heritage_names()
    return HeritageNames(
        names={
            code: english[name]
            for code, name in zip(table.code, table.name, strict=True)
            if name in english
        },
        note=NOTE,
    )

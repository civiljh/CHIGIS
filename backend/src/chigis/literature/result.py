"""`data/literature/literature.json`의 형식(문헌 검색). 지금은 판 번호와 만든 시각만 있다.
나머지 항목은 결과를 만들 때 늘린다.
"""

from typing import Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

DIRNAME: Final = "literature"
DOCUMENT_NAME: Final = "literature.json"


class LiteratureDocument(BaseModel):
    """`literature.json`."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: Literal[1]
    created_at: AwareDatetime

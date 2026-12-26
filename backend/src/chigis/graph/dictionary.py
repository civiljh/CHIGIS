"""닫힌 사전(`dictionary.json`): 설명문에서 찾을 인물·절·문헌의 이름.

사전에 없는 이름은 찾지 않는다(ADR-0010). 사전은 미리 정해 두었고(AI가 만들었다), 원년은 일반
연표의 값이다.
"""

import hashlib
from importlib import resources
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from chigis.graph.errors import GraphError

DICTIONARY_FILE: Final = "dictionary.json"
# 다른 뜻의 낱말이기도 한 묘호. 앞뒤에 임금을 가리키는 표시가 있어야 인정한다.
TEMPLE_NAME_RULE: Final = "temple_name"
KING_ROLE: Final = "왕"

EntityKind = Literal["person", "temple", "text"]


class Form(BaseModel):
    """글에 적히는 모양 하나. `context`가 있으면 같은 문장에 그 가운데 하나가 있어야 한다."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    rule: Literal["temple_name"] | None = None
    context: tuple[str, ...] | None = None


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    kind: EntityKind
    name: str
    forms: tuple[Form, ...]
    role: str | None = None
    dynasty: str | None = None
    reign_start: int | None = None
    in_gyeongju: bool | None = None
    place: str | None = None
    category: str | None = None


class Dictionary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    # 앞에 붙어 쓰는 말. 뺀 뒤에도 이름을 찾는다(`경주흥륜사`, `전민애왕릉`).
    prefixes: tuple[str, ...]
    # 띄어 쓰지 않아 규칙으로 찾을 수 없는 유산 이름 → 대상 ID
    heritage_names: dict[str, tuple[str, ...]]
    entities: tuple[Entry, ...]


def load_dictionary() -> tuple[Dictionary, str]:
    """꾸러미의 사전과 그 파일의 SHA-256."""
    data = resources.files("chigis.graph").joinpath(DICTIONARY_FILE).read_bytes()
    try:
        dictionary = Dictionary.model_validate_json(data)
    except ValidationError as error:
        raise GraphError(f"{DICTIONARY_FILE}의 형식이 올바르지 않습니다: {error}") from error
    return dictionary, hashlib.sha256(data).hexdigest()

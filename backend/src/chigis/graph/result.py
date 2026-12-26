"""`data/graph/graph.json`의 형식 (`GET /api/v1/graph`의 `result`).

선은 "설명문이나 이름에 나온다"(`mentions`)와 "도형이 겹치거나 가깝다"(`relations`)는 뜻일 뿐이다.
모든 목록의 순서는 정해져 있고(코드, ID 순), 값이 없는 항목도 `null`로 적는다.
"""

from datetime import date
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from chigis.zone.models import HeritageTypeKey

DIRNAME: Final = "graph"
DOCUMENT_NAME: Final = "graph.json"


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class GraphInputs(_Part):
    """결과를 만든 입력의 SHA-256과 사전의 판."""

    context_sha256: str
    attributes_sha256: str
    descriptions_sha256: str
    dictionary_sha256: str
    dictionary_version: int


class GraphSpatial(_Part):
    """공간 관계를 만든 방법. `verified`는 PostGIS의 결과를 Shapely와 비교했다는 뜻이다."""

    near_distance_m: float
    method: Literal["postgis", "shapely"]
    postgis_version: str | None
    verified: bool


class GraphHeritage(_Part):
    """지정유산 하나. 좌표는 지정구역(없으면 보호구역) 안의 점이다."""

    code: str
    name: str
    designation: str
    type: HeritageTypeKey | None
    era: str | None
    lon: float
    lat: float
    relocated: bool


class GraphEntity(_Part):
    """설명문이나 유산 이름에 나온 인물·절·문헌. 관계가 하나도 없는 이름은 담지 않는다."""

    id: str
    kind: Literal["person", "temple", "text"]
    name: str
    role: str | None  # 인물
    dynasty: str | None  # 인물
    reign_start: int | None  # 임금의 원년(서기)
    in_gyeongju: bool | None  # 절
    place: str | None  # 경주 밖의 절이 있는 곳
    category: str | None  # 문헌


class GraphOccurrence(_Part):
    """근거 문장 안의 자리. `start`·`end`는 `sentences[유산][sentence]`의 글자 위치(끝은 제외)다."""

    sentence: int
    start: int
    end: int
    regnal_year: int | None  # 글에 적힌 재위 연도
    year: int | None  # 함께 적힌 서기
    ok: bool | None  # 연표로 계산한 해와 서기가 맞는지. 서기가 없으면 null


class GraphMention(_Part):
    """유산의 이름(`name`)이나 설명문(`text`)에 대상이 나온다."""

    heritage: str
    entity: str
    via: list[Literal["name", "text"]]
    occurrences: list[GraphOccurrence]  # 설명문의 근거. 이름에만 나오면 빈 목록


class GraphRelation(_Part):
    """두 유산의 도형 관계. `inside`는 `a`가 `b` 안이라는 뜻이고 나머지는 방향이 없다."""

    a: str
    b: str
    kind: Literal["overlap", "inside", "same", "near"]
    value: float | None  # overlap은 겹친 넓이(㎡), near는 거리(m)


class GraphAmbiguousName(_Part):
    """누구인지 가를 수 없어 잇지 않은 이름과 나온 수."""

    name: str
    count: int


class GraphSummary(_Part):
    heritage_count: int
    entity_count: int
    mention_count: int
    relation_count: int
    ambiguous_names: list[GraphAmbiguousName]
    regnal_checked: int
    regnal_mismatched: int
    heritage_without_mention: int  # 이름과 설명문에서 대상이 하나도 없는 유산
    heritage_without_relation: int  # 대상도 도형 관계도 없는 유산


class GraphDocument(_Part):
    schema_version: Literal[1]
    created_at: date
    analysis_id: str
    inputs: GraphInputs
    spatial: GraphSpatial
    heritage: list[GraphHeritage]
    entities: list[GraphEntity]
    sentences: dict[str, list[str]]  # 유산 코드 → 근거 문장
    mentions: list[GraphMention]
    relations: list[GraphRelation]
    summary: GraphSummary
    notes: list[str]

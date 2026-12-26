"""주소로 위치 찾기 `GET /api/v1/addresses/search`, `GET /api/v1/addresses`(docs/API.md 11장).

`python -m chigis.address`가 만드는 `data/address/`를 읽으며 분석 결과와 상관없이 동작한다. 만들지
않았으면 available=false이고, 파일을 쓸 수 없으면 감추지 않고 503이다. 적은 글자는 로그와 오류
문장에 남기지 않는다(접근 로그의 질의는 `chigis.api.privacy`가 가린다).
"""

from pathlib import Path
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from chigis.address.result import AddressStore, AddressSummary
from chigis.address.search import (
    Basis,
    Kind,
    Match,
    Outcome,
    SearchResult,
    Source,
    search,
)
from chigis.api.privacy import private_errors
from chigis.errors import AppError
from chigis.results import (
    ResultResponse,
    ResultUnavailableError,
    read_result,
    unavailable_responses,
)

UNAVAILABLE_MESSAGE: Final = (
    "주소 자료 파일을 사용할 수 없습니다. backend 폴더에서 "
    "uv run python -m chigis.address 명령을 다시 실행하세요."
)
MAX_QUERY: Final = 100
DEFAULT_LIMIT: Final = 10
MAX_LIMIT: Final = 20
_LABEL: Final = "주소 찾기"

router = APIRouter(tags=["addresses"])


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AddressPlace(_Model):
    source: Source
    basis: Basis
    lon: float | None
    lat: float | None
    within_m: int | None
    bounds: tuple[float, float, float, float]
    """[서, 남, 동, 북]."""
    area_name: str | None


class AddressMatch(_Model):
    id: str
    road_address: str
    lot_address: str
    matched_lot: str | None
    building_name: str | None
    postal_code: str
    place: AddressPlace


class AddressQuery(_Model):
    kind: Kind
    name: str
    number: str | None


class AddressSearchResponse(_Model):
    available: bool
    outcome: Outcome
    query: AddressQuery | None
    total: int
    matches: list[AddressMatch]
    roads: list[str]


def create_store(data_dir: Path) -> AddressStore:
    return AddressStore(data_dir)


def get_store(request: Request) -> AddressStore:
    store: AddressStore = request.app.state.address_store
    return store


def _match(match: Match) -> AddressMatch:
    address = match.address
    place = address.place
    return AddressMatch(
        id=address.id,
        road_address=address.road_address,
        lot_address=address.lot_address,
        matched_lot=match.matched_lot,
        building_name=address.building_name or None,
        postal_code=address.postal_code,
        place=AddressPlace(
            source=place.source,
            basis=place.basis,
            lon=place.lon,
            lat=place.lat,
            within_m=place.within_m,
            bounds=place.bounds,
            area_name=place.area_name,
        ),
    )


def _response(found: SearchResult) -> AddressSearchResponse:
    query = found.query
    return AddressSearchResponse(
        available=True,
        outcome=found.outcome,
        query=None
        if query is None
        else AddressQuery(kind=query.kind, name=query.name, number=query.number),
        total=found.total,
        matches=[_match(match) for match in found.matches],
        roads=found.roads,
    )


@router.get(
    "/addresses/search",
    response_model=AddressSearchResponse,
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def search_addresses(
    store: Annotated[AddressStore, Depends(get_store)],
    q: Annotated[str, Query(min_length=1, max_length=MAX_QUERY)],
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> AddressSearchResponse:
    with private_errors(_LABEL):
        try:
            index = store.index()
        except ResultUnavailableError:
            raise AppError("data_not_ready", UNAVAILABLE_MESSAGE, 503) from None
        if index is None:
            return AddressSearchResponse(
                available=False, outcome="none", query=None, total=0, matches=[], roads=[]
            )
        return _response(search(index, q, limit))


@router.get(
    "/addresses",
    response_model=ResultResponse[AddressSummary],
    responses=unavailable_responses(UNAVAILABLE_MESSAGE),
)
def address_summary(
    store: Annotated[AddressStore, Depends(get_store)],
) -> ResultResponse[AddressSummary]:
    document = read_result(store, UNAVAILABLE_MESSAGE)
    summary = None if document is None else document.summary()
    return ResultResponse[AddressSummary](available=document is not None, result=summary)

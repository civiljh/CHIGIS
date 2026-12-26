"""적은 글자로 주소를 찾는다. 파일과 요청에 상관없는 순수 함수다(ADR-0013).

도로명 → 지번 → 건물 이름의 차례로 알아듣는다. 앞의 낱말을 하나씩 건너뛰며 도로명과 지번을 찾고,
건너뛴 낱말이 읍·면·동·리 이름이면 결과를 그곳으로 좁힌다. 없는 번호는 만들지 않고 가까운 번호를
준다. 입력한 글자는 여기서 어디에도 남기지 않는다.
"""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Final, Literal

Source = Literal["official", "building", "estimate", "area"]
Basis = Literal[
    "entrance",
    "shops",
    "same_number",
    "road_shape",
    "neighbours",
    "lots",
    "town",
    "district",
    "withheld",
]
Kind = Literal["road", "lot", "building"]
Outcome = Literal["found", "near", "none"]

NEAREST: Final = 5
"""번호가 없을 때 주는 가까운 곳의 수."""
ROAD_SUGGESTIONS: Final = 8
NAME_MIN: Final = 2
# 지하여부(0 지상, 1 지하, 2 공중)의 표기와 id의 꼬리
_LEVEL_WORDS: Final = {0: "", 1: "지하 ", 2: "공중 "}
_LEVEL_IDS: Final = {0: "", 1: "-u", 2: "-a"}
_CITY_WORDS: Final = frozenset({"경상북도", "경북", "경주시", "경주"})
_PARENTHESES: Final = re.compile(r"\([^()]*\)")
_NO_PARENTHESES: Final = str.maketrans("", "", "()")
_ROAD_NUMBER: Final = re.compile(
    r" ?(?P<level>(?:지하|공중) ?)?(?P<main>[0-9]{1,9})(?: ?- ?(?P<sub>[0-9]{1,9}))?"
    r"(?: ?번지)?(?: .*)?"
)
_LOT_NUMBER: Final = re.compile(
    r" ?(?P<mountain>산 ?)?(?P<main>[0-9]{1,9})(?: ?- ?(?P<sub>[0-9]{1,9}))?"
    r"(?: ?번지)?(?: .*)?"
)
# 전각 숫자·괄호·쉼표와 여러 모양의 붙임표를 반각으로
_HALF_WIDTH: Final = str.maketrans(
    {
        **{chr(0xFF10 + digit): str(digit) for digit in range(10)},
        **dict.fromkeys("－‐‑‒–—―−", "-"),
        "（": "(",
        "）": ")",
        "，": ",",
    }
)


@dataclass(frozen=True, slots=True)
class Place:
    """화면에 보일 자리. `area`면 점이 없고 `bounds`와 `area_name`만 있다."""

    source: Source
    basis: Basis
    lon: float | None
    lat: float | None
    within_m: int | None
    bounds: tuple[float, float, float, float]
    """[서, 남, 동, 북]."""
    area_name: str | None


@dataclass(frozen=True, slots=True)
class Address:
    road_code: str
    underground: int
    main: int
    sub: int
    road: str
    district: str
    """읍·면·동(법정)."""
    ri: str
    """동 지역은 빈 글자."""
    mountain: int
    lot_main: int
    lot_sub: int
    postal_code: str
    building_name: str
    place: Place

    @property
    def id(self) -> str:
        return f"{self.road_code}-{self.main}-{self.sub}{_LEVEL_IDS[self.underground]}"

    @property
    def road_address(self) -> str:
        """'경상북도 경주시'를 뺀 도로명주소. 읍·면은 앞에 붙인다."""
        head = f"{self.district} " if self.district.endswith(("읍", "면")) else ""
        level = _LEVEL_WORDS[self.underground]
        return f"{head}{self.road} {level}{number_text(self.main, self.sub)}"

    @property
    def lot_address(self) -> str:
        return lot_text(self.district, self.ri, self.mountain, self.lot_main, self.lot_sub)


@dataclass(frozen=True, slots=True)
class RelatedLot:
    """대표 지번이 아닌 관련 지번. `address`는 주소 목록의 차례다."""

    address: int
    district: str
    ri: str
    mountain: int
    lot_main: int
    lot_sub: int


def number_text(main: int, sub: int) -> str:
    return f"{main}-{sub}" if sub else str(main)


def lot_text(district: str, ri: str, mountain: int, main: int, sub: int) -> str:
    place = " ".join(part for part in (district, ri) if part)
    return f"{place} {'산 ' if mountain else ''}{number_text(main, sub)}"


def name_key(text: str) -> str:
    """건물 이름을 견주는 모양: 빈칸, 회사 표시 `(주)`, 남은 괄호를 뺀다."""
    return "".join(text.split()).replace("(주)", "").replace("㈜", "").translate(_NO_PARENTHESES)


@dataclass(frozen=True, slots=True)
class _LotHit:
    address: int
    related: str | None
    """관련 지번으로 찾았을 때 그 지번."""
    district: str
    ri: str
    main: int
    sub: int


@dataclass(frozen=True)
class Query:
    kind: Kind
    name: str
    number: str | None


@dataclass(frozen=True)
class Match:
    address: Address
    matched_lot: str | None = None


@dataclass(frozen=True)
class SearchResult:
    outcome: Outcome
    query: Query | None
    total: int
    matches: list[Match]
    roads: list[str]


class AddressIndex:
    """주소 목록을 도로, 지번, 건물 이름으로 찾는 색인."""

    def __init__(self, addresses: Sequence[Address], related: Sequence[RelatedLot]) -> None:
        self.addresses = list(addresses)
        self.roads: dict[str, list[int]] = defaultdict(list)
        self.numbers: dict[tuple[str, int, int], list[int]] = defaultdict(list)
        self.lots: dict[tuple[str, str, int], list[_LotHit]] = defaultdict(list)
        self.names: list[tuple[str, int]] = []
        for number, address in enumerate(self.addresses):
            self.roads[address.road].append(number)
            self.numbers[address.road, address.main, address.sub].append(number)
            self.lots[address.district, address.ri, address.mountain].append(
                _LotHit(
                    number, None, address.district, address.ri, address.lot_main, address.lot_sub
                )
            )
            if address.building_name:
                self.names.append((name_key(address.building_name), number))
        for lot in related:
            text = lot_text(lot.district, lot.ri, lot.mountain, lot.lot_main, lot.lot_sub)
            self.lots[lot.district, lot.ri, lot.mountain].append(
                _LotHit(lot.address, text, lot.district, lot.ri, lot.lot_main, lot.lot_sub)
            )
        for rows in self.roads.values():
            rows.sort(key=self._number_order)
        areas = {(district, ri) for district, ri, _ in self.lots}
        self.areas = areas
        self.districts = {district for district, _ in areas}
        self.ris = {ri for _, ri in areas if ri}
        self.longest_road = max(map(len, self.roads), default=0)

    def _number_order(self, row: int) -> tuple[int, int, int]:
        address = self.addresses[row]
        return address.main, address.sub, address.underground

    def road_order(self, row: int) -> tuple[str, int, int]:
        address = self.addresses[row]
        return address.road, address.main, address.sub

    def is_area(self, word: str) -> bool:
        return word in self.districts or word in self.ris


# --- 글자 다듬기 -------------------------------------------------------------------------------


def plain(text: str) -> str:
    """NFC와 반각, 빈칸 하나."""
    return " ".join(unicodedata.normalize("NFC", text).translate(_HALF_WIDTH).split())


def normalize(text: str) -> str:
    """`plain`에서 괄호 안과 첫 쉼표 뒤를 버린다."""
    text = plain(text)
    while (shorter := _PARENTHESES.sub(" ", text)) != text:
        text = shorter
    text = text.split("(", 1)[0].replace(")", " ")
    return " ".join(text.split(",", 1)[0].split())


def _after(spaced: str, count: int) -> str:
    """`spaced`에서 빈칸이 아닌 글자 `count`개를 지난 나머지."""
    if count == 0:
        return spaced
    seen = 0
    for position, char in enumerate(spaced):
        if char != " ":
            seen += 1
            if seen == count:
                return spaced[position + 1 :]
    return ""


def _prefixes(text: str, known: Callable[[str], bool], longest: int) -> Iterable[str]:
    """`text`의 앞부분 가운데 아는 이름. 긴 것부터."""
    for length in range(min(len(text), longest), 0, -1):
        if known(text[:length]):
            yield text[:length]


# --- 공통 --------------------------------------------------------------------------------------


def _narrow[T](
    rows: list[T], words: Sequence[str], places: Callable[[T], Collection[str]]
) -> list[T]:
    """적힌 읍·면·동·리로 좁힌다. 좁혀서 남는 것이 없으면 그 낱말로는 좁히지 않는다."""
    for word in words:
        kept = [row for row in rows if word in places(row)]
        rows = kept or rows
    return rows


def _result(
    outcome: Outcome, query: Query | None, matches: list[Match], limit: int
) -> SearchResult:
    return SearchResult(outcome, query, len(matches), matches[:limit], [])


def _near(query: Query, matches: list[Match], limit: int) -> SearchResult:
    """가까운 번호(`NEAREST`곳까지). 하나도 없으면 찾지 못한 것이다."""
    chosen = matches[:NEAREST]
    return _result("near" if chosen else "none", query, chosen, limit)


# --- 도로명 ------------------------------------------------------------------------------------


def _road_query(
    index: AddressIndex, words: Sequence[str]
) -> tuple[str, re.Match[str] | None] | None:
    """(도로명, 번호). 번호 없이 도로명만 있으면 번호가 None. 알아듣지 못하면 None."""
    spaced, compact = " ".join(words), "".join(words)
    for road in _prefixes(compact, index.roads.__contains__, index.longest_road):
        rest = _after(spaced, len(road))
        if not rest:
            return road, None
        if number := _ROAD_NUMBER.fullmatch(rest):
            return road, number
    return None


def _by_road(
    index: AddressIndex, words: Sequence[str], skipped: Sequence[str], limit: int
) -> SearchResult | None:
    understood = _road_query(index, words)
    if understood is None:
        return None
    road, number = understood

    def places(row: int) -> tuple[str, str]:
        return index.addresses[row].district, index.addresses[row].ri

    if number is None:
        rows = _narrow(index.roads[road], skipped, places)
        found = [Match(index.addresses[row]) for row in rows]
        return _result("found", Query("road", road, None), found, limit)
    main, sub = int(number["main"]), int(number["sub"] or 0)
    word = (number["level"] or "").strip()
    query = Query("road", road, f"{word} {number_text(main, sub)}".strip())
    # '지하'나 '공중'을 적었으면 그 주소만. 적지 않았으면 같은 번호를 모두 준다.
    exact = [
        row
        for row in index.numbers.get((road, main, sub), [])
        if not word or _LEVEL_WORDS[index.addresses[row].underground].strip() == word
    ]
    if exact:
        rows = _narrow(exact, skipped, places)
        return _result("found", query, [Match(index.addresses[row]) for row in rows], limit)
    nearby = sorted(
        _narrow(index.roads[road], skipped, places),
        key=lambda row: (
            abs(index.addresses[row].main - main),
            abs(index.addresses[row].sub - sub),
            index.addresses[row].main,
            index.addresses[row].sub,
        ),
    )
    return _near(query, [Match(index.addresses[row]) for row in nearby], limit)


# --- 지번 --------------------------------------------------------------------------------------


def _lot_areas(index: AddressIndex, district: str, ri: str) -> list[tuple[str, str]]:
    """적은 읍·면·동과 리가 가리키는 곳. 읍·면만 적으면 비어 있다(번지는 리 안에서만 정해진다)."""
    if ri:
        return sorted(area for area in index.areas if area[1] == ri and district in ("", area[0]))
    return [(district, "")] if (district, "") in index.areas else []


def _lot_query(
    index: AddressIndex, words: Sequence[str]
) -> tuple[list[tuple[str, str]], str, re.Match[str]] | None:
    """(곳들, 적은 곳 이름, 번지). 알아듣지 못하면 None."""
    spaced, compact = " ".join(words), "".join(words)
    longest = max(map(len, index.districts | index.ris), default=0)
    districts = [*_prefixes(compact, index.districts.__contains__, longest), ""]
    for district in districts:
        tail = compact[len(district) :]
        for ri in [*_prefixes(tail, index.ris.__contains__, longest), ""]:
            areas = _lot_areas(index, district, ri)
            if not areas:
                continue
            number = _LOT_NUMBER.fullmatch(_after(spaced, len(district) + len(ri)))
            if number:
                name = " ".join(part for part in (district, ri) if part)
                return areas, name, number
    return None


def _lot_matches(index: AddressIndex, hits: Iterable[_LotHit]) -> list[Match]:
    """주소마다 한 번. 앞의 것이 남는다(대표 지번이 관련 지번보다 앞이어야 한다)."""
    seen: set[int] = set()
    matches = []
    for hit in hits:
        if hit.address not in seen:
            seen.add(hit.address)
            matches.append(Match(index.addresses[hit.address], hit.related))
    return matches


def _by_lot(
    index: AddressIndex, words: Sequence[str], skipped: Sequence[str], limit: int
) -> SearchResult | None:
    understood = _lot_query(index, words)
    if understood is None:
        return None
    areas, name, number = understood
    mountain = 1 if number["mountain"] else 0
    main, sub = int(number["main"]), int(number["sub"] or 0)
    query = Query("lot", name, ("산 " if mountain else "") + number_text(main, sub))
    pool = [hit for area in areas for hit in index.lots.get((*area, mountain), [])]
    pool = _narrow(pool, skipped, lambda hit: (hit.district, hit.ri))
    exact = sorted(
        (hit for hit in pool if (hit.main, hit.sub) == (main, sub)),
        key=lambda hit: (hit.related is not None, index.road_order(hit.address)),
    )
    if exact:
        return _result("found", query, _lot_matches(index, exact), limit)
    nearby = sorted(
        pool,
        key=lambda hit: (
            abs(hit.main - main),
            abs(hit.sub - sub),
            hit.related is not None,
            index.road_order(hit.address),
        ),
    )
    return _near(query, _lot_matches(index, nearby), limit)


# --- 건물 이름 ---------------------------------------------------------------------------------


def _name_rank(name: str, wanted: Sequence[str]) -> int | None:
    """0 같은 이름, 1 앞부분이 같음, 2 들어 있음. 아니면 None."""
    ranks = [
        0 if name == text else 1 if name.startswith(text) else 2 for text in wanted if text in name
    ]
    return min(ranks, default=None)


def _by_name(index: AddressIndex, texts: Sequence[str], limit: int) -> tuple[list[Match], int]:
    wanted = [key for key in dict.fromkeys(map(name_key, texts)) if len(key) >= NAME_MIN]
    ranked = []
    for name, row in index.names:
        rank = _name_rank(name, wanted)
        if rank is not None:
            ranked.append((rank, name, index.road_order(row), row))
    ranked.sort()
    return [Match(index.addresses[row]) for *_, row in ranked[:limit]], len(ranked)


def _natural(name: str) -> list[tuple[int, str]]:
    """'2번길'이 '10번길'보다 앞서는 차례."""
    parts = re.split(r"([0-9]+)", name)
    return [(int(part), "") if part.isdigit() else (-1, part) for part in parts if part]


def _road_suggestions(index: AddressIndex, words: Sequence[str]) -> list[str]:
    """도로 이름의 앞부분만 적었을 때 그 글자로 시작하는 도로. 앞의 읍·면·동·리는 건너뛴다."""
    start = 0
    while start < len(words) and index.is_area(words[start]):
        start += 1
    typed, skipped = "".join(words[start:]), words[:start]
    if not typed or typed in index.roads:
        return []

    def places(road: str) -> set[str]:
        return {
            value
            for row in index.roads[road]
            for value in (index.addresses[row].district, index.addresses[row].ri)
        }

    names = [road for road in index.roads if road.startswith(typed)]
    return sorted(_narrow(names, skipped, places), key=_natural)[:ROAD_SUGGESTIONS]


# --- 찾기 --------------------------------------------------------------------------------------


def search(index: AddressIndex, text: str, limit: int) -> SearchResult:
    cleaned = normalize(text)
    words = [word for word in cleaned.split() if word not in _CITY_WORDS]
    for start in range(len(words)):
        skipped = [word for word in words[:start] if index.is_area(word)]
        found = _by_road(index, words[start:], skipped, limit) or _by_lot(
            index, words[start:], skipped, limit
        )
        if found:
            return found
    stripped = " ".join(words)
    # 건물 이름에는 '경주'나 괄호가 들어 있기도 해 다듬기 전의 글자로도 찾는다.
    matches, total = _by_name(index, [stripped, cleaned, plain(text)], limit)
    roads = _road_suggestions(index, words)
    if not total:
        return SearchResult("none", None, 0, [], roads)
    query = Query("building", stripped or cleaned, None)
    return SearchResult("found", query, total, matches, roads)

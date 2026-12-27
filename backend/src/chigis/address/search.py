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
from typing import Any, Final, Literal, overload

import numpy as np
from numpy.typing import NDArray

from chigis.address.columns import (
    Column,
    NumberColumn,
    TextColumn,
    number_column,
    text_column,
)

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


FIELDS: Final = (
    "road_code",
    "underground",
    "main",
    "sub",
    "road",
    "district",
    "ri",
    "mountain",
    "lot_main",
    "lot_sub",
    "postal_code",
    "building_name",
    "source",
    "basis",
    "lon",
    "lat",
    "within_m",
    "west",
    "south",
    "east",
    "north",
    "area_name",
)
"""주소 하나를 편 값의 이름과 차례(`address_values`). 주소 표의 열과 같다."""
_TEXT_FIELDS: Final = frozenset(
    {"road_code", "road", "district", "ri", "postal_code", "building_name", "source", "basis"}
    | {"area_name"}
)


def address_values(address: Address) -> tuple[object, ...]:
    place = address.place
    return (
        address.road_code,
        address.underground,
        address.main,
        address.sub,
        address.road,
        address.district,
        address.ri,
        address.mountain,
        address.lot_main,
        address.lot_sub,
        address.postal_code,
        address.building_name,
        place.source,
        place.basis,
        place.lon,
        place.lat,
        place.within_m,
        *place.bounds,
        place.area_name,
    )


class AddressTable(Sequence[Address]):
    """주소 목록. 열로 들고 있다가 꺼내는 행만 `Address`로 만든다."""

    def __init__(self, columns: Sequence[Column], rows: int) -> None:
        """`columns`는 `FIELDS`의 차례다."""
        self._columns = dict(zip(FIELDS, columns, strict=True))
        self._rows = rows

    @classmethod
    def of(cls, addresses: Sequence[Address]) -> "AddressTable":
        rows = [address_values(address) for address in addresses]
        columns: list[Column] = []
        for number, name in enumerate(FIELDS):
            values: list[Any] = [row[number] for row in rows]
            build = text_column if name in _TEXT_FIELDS else number_column
            columns.append(build(values))
        return cls(columns, len(rows))

    def __len__(self) -> int:
        return self._rows

    @overload
    def __getitem__(self, row: int) -> Address: ...
    @overload
    def __getitem__(self, row: slice) -> list[Address]: ...
    def __getitem__(self, row: int | slice) -> Address | list[Address]:
        if isinstance(row, slice):
            return [self[number] for number in range(*row.indices(self._rows))]
        if not -self._rows <= row < self._rows:
            raise IndexError(row)
        v: list[Any] = [column[row] for column in self._columns.values()]
        place = Place(v[12], v[13], v[14], v[15], v[16], (v[17], v[18], v[19], v[20]), v[21])
        return Address(*[*v[:12], place])

    def value(self, name: str, row: int) -> Any:
        return self._columns[name][row]

    def numbers(self, name: str) -> NDArray[Any]:
        """빈 값이 없는 수 열."""
        column = self._columns[name]
        assert isinstance(column, NumberColumn)  # noqa: S101
        assert column.missing is None  # noqa: S101
        return column.values

    def texts(self, name: str) -> TextColumn:
        column = self._columns[name]
        assert isinstance(column, TextColumn)  # noqa: S101
        return column


def number_text(main: int, sub: int) -> str:
    return f"{main}-{sub}" if sub else str(main)


def lot_text(district: str, ri: str, mountain: int, main: int, sub: int) -> str:
    place = " ".join(part for part in (district, ri) if part)
    return f"{place} {'산 ' if mountain else ''}{number_text(main, sub)}"


def name_key(text: str) -> str:
    """건물 이름을 견주는 모양: 빈칸, 회사 표시 `(주)`, 남은 괄호를 뺀다."""
    return "".join(text.split()).replace("(주)", "").replace("㈜", "").translate(_NO_PARENTHESES)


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


class _Numbers:
    """(도로명, 본번, 부번)의 주소 행. 주소 목록의 차례다."""

    def __init__(
        self, roads: dict[str, NDArray[np.int64]], main: NDArray[Any], sub: NDArray[Any]
    ) -> None:
        self._roads = roads
        self._main = main
        self._sub = sub

    def get(self, key: tuple[str, int, int], default: list[int] | None = None) -> list[int]:
        road, main, sub = key
        rows = self._roads.get(road)
        if rows is not None:
            found = rows[(self._main[rows] == main) & (self._sub[rows] == sub)]
            if found.size:
                return sorted(found.tolist())
        return [] if default is None else default

    def __getitem__(self, key: tuple[str, int, int]) -> list[int]:
        rows = self.get(key)
        if not rows:
            raise KeyError(key)
        return rows


def _group_by_road(table: AddressTable) -> dict[str, NDArray[np.int64]]:
    """도로명 → 행(본번, 부번, 지하 차례). 도로명은 처음 나온 차례다."""
    road = table.texts("road")
    codes = road.codes
    order = np.lexsort(
        (table.numbers("underground"), table.numbers("sub"), table.numbers("main"), codes)
    )
    starts = np.flatnonzero(np.diff(codes[order], prepend=-1))
    groups = {}
    for start, rows in zip(starts.tolist(), np.split(order, starts[1:]), strict=True):
        name = road.pool[codes[order[start]]]
        if name is None:
            raise ValueError("도로명이 빈 주소가 있습니다")
        groups[name] = rows
    return groups


def _road_ranks(table: AddressTable, roads: Collection[str]) -> NDArray[np.int32]:
    """(도로명, 본번, 부번)의 차례를 수로. 같은 값은 같은 수라 차례 매기기가 앞뒤를 보존한다."""
    road = table.texts("road")
    rank_of = {name: rank for rank, name in enumerate(sorted(roads))}
    name_rank = np.array([rank_of.get(name or "", -1) for name in road.pool])[road.codes]
    keys = (table.numbers("sub"), table.numbers("main"), name_rank)
    order = np.lexsort(keys)
    changed = np.zeros(len(order), dtype=bool)
    for key in keys:
        changed[1:] |= key[order][1:] != key[order][:-1]
    ranks = np.empty(len(order), dtype=np.int32)
    ranks[order] = np.cumsum(changed)
    return ranks


class AddressIndex:
    """주소 목록을 도로, 지번, 건물 이름으로 찾는 색인.

    지번의 '자리'는 주소 목록의 차례(대표 지번) 뒤에 관련 지번을 이은 번호다.
    """

    def __init__(self, addresses: Sequence[Address], related: Sequence[RelatedLot]) -> None:
        table = addresses if isinstance(addresses, AddressTable) else AddressTable.of(addresses)
        self.addresses = table
        self.roads = _group_by_road(table) if len(table) else {}
        self.numbers = _Numbers(self.roads, table.numbers("main"), table.numbers("sub"))
        self.road_rank = _road_ranks(table, self.roads)
        self.lots = self._group_lots(related)
        count = len(table)
        self.lot_address = np.concatenate(
            [np.arange(count), np.array([lot.address for lot in related], dtype=np.int64)]
        ).astype(np.int32)
        self.lot_related = np.arange(len(self.lot_address)) >= count
        self.lot_main = np.concatenate(
            [table.numbers("lot_main"), np.array([lot.lot_main for lot in related], np.int64)]
        ).astype(np.int32)
        self.lot_sub = np.concatenate(
            [table.numbers("lot_sub"), np.array([lot.lot_sub for lot in related], np.int64)]
        ).astype(np.int32)
        # 관련 지번의 글자를 다시 만들 때 쓰는, 자리마다의 곳.
        self.lot_keys = list(self.lots)
        self.lot_key = np.empty(len(self.lot_address), dtype=np.int32)
        for number, hits in enumerate(self.lots.values()):
            self.lot_key[hits] = number
        buildings = table.texts("building_name")
        keys = [name_key(name) if name else "" for name in buildings.pool]
        self.names = [
            (keys[code], row)
            for row, code in enumerate(buildings.codes.tolist())
            if buildings.pool[code]
        ]
        areas = {(district, ri) for district, ri, _ in self.lots}
        self.areas = areas
        self.districts = {district for district, _ in areas}
        self.ris = {ri for _, ri in areas if ri}
        self.longest_road = max(map(len, self.roads), default=0)

    def _group_lots(
        self, related: Sequence[RelatedLot]
    ) -> dict[tuple[str, str, int], NDArray[np.int32]]:
        """(읍·면·동, 리, 산 여부) → 지번의 자리."""
        table = self.addresses
        groups: dict[tuple[str, str, int], list[int]] = defaultdict(list)
        district, ri = table.texts("district"), table.texts("ri")
        mountain = table.numbers("mountain").tolist()
        for row, (one, two, flag) in enumerate(
            zip(district.codes.tolist(), ri.codes.tolist(), mountain, strict=True)
        ):
            groups[district.pool[one] or "", ri.pool[two] or "", flag].append(row)
        for offset, lot in enumerate(related):
            groups[lot.district, lot.ri, lot.mountain].append(len(table) + offset)
        return {key: np.array(hits, dtype=np.int32) for key, hits in groups.items()}

    def places(self, row: int) -> tuple[str, str]:
        return self.addresses.value("district", row), self.addresses.value("ri", row)

    def road_order(self, row: int) -> tuple[str, int, int]:
        value = self.addresses.value
        return value("road", row), value("main", row), value("sub", row)

    def match(self, row: int) -> Match:
        return Match(self.addresses[row])

    def lot_match(self, hit: int) -> Match:
        """`hit` 자리의 주소. 관련 지번으로 찾았으면 그 지번을 함께 적는다."""
        row = int(self.lot_address[hit])
        if not self.lot_related[hit]:
            return self.match(row)
        district, ri, mountain = self.lot_keys[self.lot_key.item(hit)]
        main, sub = int(self.lot_main[hit]), int(self.lot_sub[hit])
        return Match(self.addresses[row], lot_text(district, ri, mountain, main, sub))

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
    outcome: Outcome,
    query: Query | None,
    hits: Sequence[int],
    limit: int,
    match: Callable[[int], Match],
) -> SearchResult:
    """`hits`는 찾은 것 모두의 번호다. `Match`는 보여 줄 만큼만 만든다."""
    return SearchResult(outcome, query, len(hits), [match(hit) for hit in hits[:limit]], [])


def _near(
    query: Query, hits: Sequence[int], limit: int, match: Callable[[int], Match]
) -> SearchResult:
    """가까운 번호(`NEAREST`곳까지). 하나도 없으면 찾지 못한 것이다."""
    chosen = hits[:NEAREST]
    return _result("near" if chosen else "none", query, chosen, limit, match)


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

    if number is None:
        rows = _narrow(index.roads[road].tolist(), skipped, index.places)
        return _result("found", Query("road", road, None), rows, limit, index.match)
    main, sub = int(number["main"]), int(number["sub"] or 0)
    word = (number["level"] or "").strip()
    query = Query("road", road, f"{word} {number_text(main, sub)}".strip())
    # '지하'나 '공중'을 적었으면 그 주소만. 적지 않았으면 같은 번호를 모두 준다.
    exact = [
        row
        for row in index.numbers.get((road, main, sub), [])
        if not word or _LEVEL_WORDS[index.addresses.value("underground", row)].strip() == word
    ]
    if exact:
        rows = _narrow(exact, skipped, index.places)
        return _result("found", query, rows, limit, index.match)
    pool = np.array(_narrow(index.roads[road].tolist(), skipped, index.places), dtype=np.int64)
    mains = index.addresses.numbers("main")[pool].astype(np.int64)
    subs = index.addresses.numbers("sub")[pool].astype(np.int64)
    nearby = pool[np.lexsort((subs, mains, np.abs(subs - sub), np.abs(mains - main)))]
    return _near(query, nearby.tolist(), limit, index.match)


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


def _once_per_address(index: AddressIndex, hits: NDArray[np.int32]) -> list[int]:
    """주소마다 한 번. 앞의 것이 남는다(대표 지번이 관련 지번보다 앞이어야 한다)."""
    _, first = np.unique(index.lot_address[hits], return_index=True)
    kept: list[int] = hits[np.sort(first)].tolist()
    return kept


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
    # 한 곳의 지번은 읍·면·동·리가 모두 같아 곳을 좁히는 것이 지번을 좁히는 것과 같다.
    keys = [(*area, mountain) for area in areas if (*area, mountain) in index.lots]
    keys = _narrow(keys, skipped, lambda key: key[:2])
    pool = np.concatenate([index.lots[key] for key in keys]) if keys else np.empty(0, np.int32)
    mains, subs = index.lot_main[pool], index.lot_sub[pool]

    def ordered(hits: NDArray[np.int32], *first: NDArray[np.int64]) -> NDArray[np.int32]:
        """`first`(뒤의 것이 먼저), 대표 지번, 도로명 주소의 차례."""
        rank = index.road_rank[index.lot_address[hits]]
        return hits[np.lexsort((rank, index.lot_related[hits], *first))]

    exact = ordered(pool[(mains == main) & (subs == sub)])
    if exact.size:
        return _result("found", query, _once_per_address(index, exact), limit, index.lot_match)
    far_sub = np.abs(subs.astype(np.int64) - sub)
    far_main = np.abs(mains.astype(np.int64) - main)
    nearby = ordered(pool, far_sub, far_main)
    return _near(query, _once_per_address(index, nearby), limit, index.lot_match)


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
    return [index.match(row) for *_, row in ranked[:limit]], len(ranked)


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
        return {value for row in index.roads[road].tolist() for value in index.places(row)}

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

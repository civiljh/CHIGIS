"""찾기. 도로·동·리 이름과 번호는 모두 지어낸 것이다."""

import unicodedata

import pytest

from chigis.address.search import (
    Address,
    AddressIndex,
    Place,
    RelatedLot,
    SearchResult,
    search,
)

PLACE = Place("building", "shops", 129.2, 35.84, 100, (129.1, 35.8, 129.3, 35.9), None)


def address(
    road: str,
    main: int,
    sub: int = 0,
    district: str = "가상동",
    ri: str = "",
    lot: tuple[int, int, int] = (0, 1, 0),
    name: str = "",
    underground: int = 0,
) -> Address:
    """`lot`은 (산 여부, 본번, 부번)."""
    mountain, lot_main, lot_sub = lot
    code = f"4713{abs(hash(road)) % 10**8:08d}"
    return Address(
        code, underground, main, sub, road, district, ri, mountain, lot_main, lot_sub,
        "00000", name, PLACE,
    )  # fmt: skip


ADDRESSES = [
    address("시험로", 1, lot=(0, 11, 0), name="시험 마을회관"),
    address("시험로", 5, lot=(0, 12, 3), name="(주)가상산업"),
    address("시험로", 5, underground=1, lot=(0, 13, 0)),
    address("시험로", 14, lot=(0, 14, 0), name="마을회관 별관"),
    address("시험로", 14, 2, lot=(0, 14, 2)),
    address("시험로", 20, lot=(0, 20, 0)),
    address("시험로", 30, district="가상읍", ri="가상리", lot=(0, 30, 0), name="경주가상역"),
    address("시험로", 40, district="가상읍", ri="가상리", lot=(1, 12, 3)),
    address("시험로1길", 2, lot=(0, 50, 0)),
    address("시험로10길", 3, district="가상읍", ri="가상리", lot=(0, 51, 0)),
    address("시험로181번길", 5, lot=(0, 60, 0)),
    address("다른길", 7, district="나상면", ri="가상리", lot=(0, 30, 0), name="가상산업 창고"),
]
RELATED = [RelatedLot(3, "가상동", "", 0, 900, 1), RelatedLot(5, "가상동", "", 0, 14, 0)]
INDEX = AddressIndex(ADDRESSES, RELATED)


def find(text: str, limit: int = 10) -> SearchResult:
    return search(INDEX, text, limit)


def shown(result: SearchResult) -> list[str]:
    return [match.address.road_address for match in result.matches]


@pytest.mark.parametrize(
    "text",
    [
        "시험로 14-2",
        "시험로14-2",
        "시험로 14 - 2",
        "  시험로   14-2  ",
        "경상북도 경주시 시험로 14-2",
        "경북 경주 시험로 14-2",
        "시험로 14-2 (가상동)",
        "시험로 14-2, 2층",
        "시험로 14-2 2층",
        "시험로 14-2번지",
        "시험로　１４－２",
        "가상동 시험로 14-2",
        unicodedata.normalize("NFD", "시험로 14-2"),
    ],
)
def test_the_forms_of_a_road_address(text: str) -> None:
    result = find(text)

    assert result.outcome == "found"
    assert result.query is not None
    assert (result.query.kind, result.query.name, result.query.number) == ("road", "시험로", "14-2")
    assert shown(result) == ["시험로 14-2"]


@pytest.mark.parametrize("text", ["시험로181번길 5", "시험로 181번길 5", "시험로181번길5"])
def test_side_roads_are_read_with_their_number(text: str) -> None:
    result = find(text)

    assert result.outcome == "found"
    assert shown(result) == ["시험로181번길 5"]


def test_a_missing_side_road_is_not_read_as_a_number_of_the_main_road() -> None:
    assert find("시험로 14번길 5").outcome == "none"


def test_a_missing_number_gives_the_nearest_ones() -> None:
    result = find("시험로 15")

    assert result.outcome == "near"
    assert result.total == 5
    assert shown(result) == [
        "시험로 14",
        "시험로 14-2",
        "시험로 20",
        "시험로 5",
        "시험로 지하 5",
    ]


def test_underground_addresses_are_told_apart() -> None:
    both = find("시험로 5")
    under = find("시험로 지하 5")

    assert shown(both) == ["시험로 5", "시험로 지하 5"]
    assert shown(under) == ["시험로 지하 5"]
    assert under.query is not None
    assert under.query.number == "지하 5"
    assert len({match.address.id for match in both.matches}) == 2


def test_a_road_without_a_number_lists_its_addresses_in_order() -> None:
    result = find("시험로", limit=3)

    assert result.outcome == "found"
    assert result.total == 8
    assert shown(result) == ["시험로 1", "시험로 5", "시험로 지하 5"]
    assert result.query is not None
    assert result.query.number is None


def test_area_words_narrow_the_list() -> None:
    result = find("가상읍 시험로")

    assert shown(result) == ["가상읍 시험로 30", "가상읍 시험로 40"]


def test_an_area_word_that_leaves_nothing_is_ignored() -> None:
    assert shown(find("나상면 시험로 1")) == ["시험로 1"]


@pytest.mark.parametrize(
    "text", ["가상동 14-2", "가상동14-2", "경주시 가상동 14-2번지", "가상동 14-2 (시험)"]
)
def test_the_forms_of_a_lot_address(text: str) -> None:
    result = find(text)

    assert result.outcome == "found"
    assert result.query is not None
    assert (result.query.kind, result.query.number) == ("lot", "14-2")
    assert shown(result) == ["시험로 14-2"]


def test_a_mountain_lot_is_separate() -> None:
    mountain = find("가상리 산 12-3")
    plain = find("가상동 12-3")

    assert shown(mountain) == ["가상읍 시험로 40"]
    assert mountain.query is not None
    assert mountain.query.number == "산 12-3"
    assert mountain.matches[0].address.lot_address == "가상읍 가상리 산 12-3"
    assert shown(plain) == ["시험로 5"]
    assert find("가상리산12-3").outcome == "found"


def test_a_ri_name_alone_looks_in_every_place_with_it() -> None:
    result = find("가상리 30")

    assert result.outcome == "found"
    # 도로 이름과 번호의 차례
    assert shown(result) == ["나상면 다른길 7", "가상읍 시험로 30"]
    assert shown(find("나상면 가상리 30")) == ["나상면 다른길 7"]


def test_a_related_lot_is_named_and_the_main_lot_comes_first() -> None:
    related = find("가상동 900-1")
    both = find("가상동 14")

    assert shown(related) == ["시험로 14"]
    assert related.matches[0].matched_lot == "가상동 900-1"
    # 14는 '시험로 14'의 대표 지번이면서 '시험로 20'의 관련 지번이다.
    assert shown(both) == ["시험로 14", "시험로 20"]
    assert [match.matched_lot for match in both.matches] == [None, "가상동 14"]


def test_a_missing_lot_gives_the_nearest_ones() -> None:
    result = find("가상동 13-7")

    assert result.outcome == "near"
    assert shown(result)[0] == "시험로 지하 5"
    assert result.total == 5


def test_an_eup_without_a_ri_is_not_a_lot() -> None:
    assert find("가상읍 30").outcome == "none"


@pytest.mark.parametrize(
    "text", ["가상산업", "(주)가상산업", "㈜가상산업", "(주) 가상 산업", "가상 산업"]
)
def test_building_names_ignore_spaces_and_company_marks(text: str) -> None:
    result = find(text)

    assert result.outcome == "found"
    assert shown(result) == ["시험로 5", "나상면 다른길 7"]
    assert result.query is not None
    assert result.query.kind == "building"


def test_building_names_rank_exact_then_start_then_inside() -> None:
    assert shown(find("마을회관")) == ["시험로 14", "시험로 1"]


def test_a_city_word_can_be_part_of_a_building_name() -> None:
    assert shown(find("경주가상역")) == ["가상읍 시험로 30"]


def test_one_letter_is_not_enough_for_a_building() -> None:
    assert find("관").outcome == "none"


def test_the_start_of_a_road_name_suggests_roads() -> None:
    result = find("시험")

    assert result.roads == ["시험로", "시험로1길", "시험로10길", "시험로181번길"]
    assert result.outcome == "found"  # 건물 이름 '시험 마을회관'도 맞는다
    assert shown(result) == ["시험로 1"]
    assert find("시험로1").roads == []  # 번호로 알아듣는다
    assert find("가상읍 시험로1").roads == []
    assert find("가상읍 시").roads == ["시험로", "시험로10길"]


def test_nothing_is_understood() -> None:
    result = find("없는 곳 7")

    assert (result.outcome, result.query, result.total, result.matches, result.roads) == (
        "none",
        None,
        0,
        [],
        [],
    )
    assert find("   ").outcome == "none"
    assert find("(괄호)").outcome == "none"


def test_the_limit_cuts_the_list_but_not_the_total() -> None:
    result = find("마을회관", limit=1)

    assert (len(result.matches), result.total) == (1, 2)

"""열로 든 주소 목록이 `Address`를 그대로 돌려주는지와 색인의 차례."""

from chigis.address.columns import number_column, text_column
from chigis.address.search import Address, AddressIndex, Place, RelatedLot, search
from tests.address.test_search import ADDRESSES, PLACE, address

AREA = Place("area", "town", None, None, None, (129.0, 35.0, 129.5, 35.5), "가상동")


def test_every_address_comes_back_as_it_went_in() -> None:
    blank = Address("471300000001", 2, 1, 0, "빈터길", "가상동", "", 0, 70, 0, "00000", "", AREA)
    addresses = [*ADDRESSES, blank]
    index = AddressIndex(addresses, [])

    assert list(index.addresses) == addresses
    assert len(index.addresses) == len(addresses)
    assert index.addresses[-1] == addresses[-1]
    assert index.addresses[:2] == addresses[:2]
    assert index.addresses[0].place == PLACE


def test_numbers_and_floats_stay_python_values_and_blanks_stay_blank() -> None:
    whole, real = number_column([1, None, 3]), number_column([1.5, None])

    assert [whole[0], whole[1], whole[2]] == [1, None, 3]
    assert type(whole[0]) is int
    assert [real[0], real[1]] == [1.5, None]
    assert number_column([None, None])[1] is None
    assert [text_column(["가", None, "가"])[row] for row in range(3)] == ["가", None, "가"]


def test_hits_for_one_number_keep_the_order_of_the_list() -> None:
    addresses = [
        address("겹친길", 3, underground=1),
        address("겹친길", 3),
        address("겹친길", 1),
    ]
    index = AddressIndex(addresses, [])

    assert index.numbers["겹친길", 3, 0] == [0, 1]
    assert index.roads["겹친길"].tolist() == [2, 1, 0]
    assert index.numbers.get(("겹친길", 999_999_999, 0)) == []


def test_an_empty_list_finds_nothing() -> None:
    index = AddressIndex([], [])

    assert search(index, "시험로 1", 10).outcome == "none"
    assert search(index, "마을회관", 10).total == 0


def test_a_related_lot_of_a_mountain_names_that_lot() -> None:
    index = AddressIndex(ADDRESSES, [RelatedLot(0, "가상읍", "가상리", 1, 77, 2)])

    found = search(index, "가상리 산 77-2", 10)

    assert [match.matched_lot for match in found.matches] == ["가상읍 가상리 산 77-2"]
    assert found.matches[0].address == ADDRESSES[0]

"""닫힌 사전으로 이름 찾기. 문장은 모두 지어낸 것이다."""

import pytest

from chigis.graph.dictionary import load_dictionary
from chigis.graph.names import NameFinder, suffix_allowed
from chigis.graph.regnal import Regnal

FINDER = NameFinder(load_dictionary()[0])


def found(text: str) -> list[tuple[str, str]]:
    """(글에 적힌 모양, 대상 ID)."""
    return [(text[o.start : o.end], o.entity_id) for o in FINDER.find(text).occurrences]


def ids(text: str) -> list[str]:
    return [entity for _, entity in found(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("이곳에는 사천왕을 새긴 돌이 있다.", []),
        ("사천왕사는 통일을 기념하였다.", ["temple:사천왕사"]),
        ("관찰사가 발굴조사를 하였다.", []),
        ("원광법사가 이곳에 머물렀다.", ["person:원광"]),
        ("흥무대왕의 무덤이라 한다.", ["person:김유신"]),
        ("경덕왕릉은 남쪽에 있다.", ["person:경덕왕"]),
        ("헌강왕비가 이곳에 왔다.", []),
        ("태종무열왕비의 받침이다.", []),
        ("감은사지에 두 탑이 있다.", ["temple:감은사"]),
        ("경주흥륜사에서 왔다.", ["temple:흥륜사"]),
        ("신라경덕왕릉으로 전한다.", ["person:경덕왕"]),
        ("전민애왕릉이라 부른다.", ["person:민애왕"]),
        ("신선사상이 담겨 있다.", []),
        ("신선사에 새긴 불상이다.", ["temple:신선사"]),
        ("당 고종이 사신을 보냈다.", []),
        ("당나라 태종의 글씨이다.", []),
        ("원 세종 때의 일이다.", []),
        ("선조들의 뜻을 기린다.", []),
        ("조선 선조들의 학문이다.", []),
        ("우왕좌왕하였다.", []),
        ("조각가 김양도가 만들었다.", []),
        ("삼국유사에는 이렇게 적었다.", ["text:삼국유사"]),
        ("문종실록(文宗實錄)에 따른다.", ["text:문종실록"]),
    ],
)
def test_names_in_a_sentence(text: str, expected: list[str]) -> None:
    assert ids(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # `불국사역`은 기차역이다. 뒤에 무엇이 이어져도 절이 아니다.
        ("불국사역 광장으로 옮겼다.", []),
        ("불국사역에서 가깝다.", []),
        ("불국사역사를 새로 지었다.", []),
        ("경주불국사역의 앞이다.", []),
        # 띄어 쓴 `불국사 역사`와 한자 寺域을 적은 `불국사역`은 절이다.
        ("불국사 역사를 적은 글이다.", ["temple:불국사"]),
        ("불국사역(佛國寺域)을 조사하였다.", ["temple:불국사"]),
        ("분황사역에는 우물이 있다.", ["temple:분황사"]),
    ],
)
def test_a_word_that_holds_a_temple_name_is_not_the_temple(text: str, expected: list[str]) -> None:
    assert ids(text) == expected


def test_the_queen_and_the_monk_of_similar_names() -> None:
    assert found("혜공왕 때에 세웠다.") == [("혜공왕", "person:혜공왕")]
    assert found("혜공(惠空)이 머물렀다.") == [("혜공", "person:혜공")]
    assert found("혜공이 머물렀다.") == []
    assert found("월명부인의 아들이다.") == [("월명부인", "person:월명부인")]
    assert found("월명이 제망매가를 지었다.") == [
        ("월명", "person:월명사"),
        ("제망매가", "text:제망매가"),
    ]
    assert found("월명이 걸었다.") == []


def test_names_that_need_a_word_in_the_same_sentence() -> None:
    assert ids("의상대사가 창건하였다.") == ["person:의상"]
    assert ids("의상을 입었다.") == []
    assert ids("원효·의상 두 스님의 일이다.") == ["person:원효", "person:의상"]


def test_the_longest_name_decides() -> None:
    assert found("태종 무열왕의 능이다.") == [("태종 무열왕", "person:무열왕")]
    assert found("태종무열왕대인 654년에 태어났다.") == [("태종무열왕", "person:무열왕")]
    assert found("태종 무열왕비가 있다.") == []


def test_persons_take_titles_and_kings_take_tombs_and_reigns() -> None:
    assert ids("김유신묘를 둘러보았다.") == ["person:김유신"]
    assert ids("김유신장군의 무덤이다.") == ["person:김유신"]
    assert ids("진흥왕시대의 비석이다.") == ["person:진흥왕"]
    assert ids("선덕여왕연간에 지었다.") == ["person:선덕여왕"]
    assert ids("김유신릉이라 한다.") == []


@pytest.mark.parametrize(
    ("category", "tail", "allowed"),
    [
        ("king", "", True),
        ("king", "의", True),
        ("king", "릉", True),
        ("king", "릉에서", True),
        ("king", "대인", True),
        ("king", "비", False),
        ("king", "릉비", False),
        ("king", "장군", False),
        ("person", "장군", True),
        ("person", "부인의", True),
        ("person", "묘를", True),
        ("person", "릉", False),
        ("person", "도가", False),
        ("temple", "지", True),
        ("temple", "터에서", True),
        ("temple", "상", False),
        ("temple", "상이", False),
        ("text", "아무말", True),
    ],
)
def test_the_table_of_letters_allowed_after_a_name(category: str, tail: str, allowed: bool) -> None:
    assert suffix_allowed(category, tail) is allowed  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("조선 명종 2∼8년(1547∼1553)에 지었다.", "person:조선 명종"),
        ("고려 명종 때 세웠다.", "person:고려 명종"),
        ("조선 시대 영조 때 지었다.", "person:조선 영조"),
        ("조선시대 정조 때 지었다.", "person:조선 정조"),
        ("선조(宣祖) 5년(1572)에 지었다.", "person:조선 선조"),
        ("정조正祖 22년1798에 창건하였다.", "person:조선 정조"),
        ("영조 20년(1744)경 지었다.", "person:조선 영조"),
        ("고종 13년1876에는 벼슬을 주었다.", "person:조선 고종"),
        ("고려 정종 2년(1036)에 세웠다.", "person:고려 정종(10대)"),
        ("1707년(숙종 33) 주민들이 옮겼다.", "person:조선 숙종"),
        ("왕의 위패를 조선 태조에게 올렸다.", "person:조선 태조"),
    ],
)
def test_temple_names_need_a_country_hanja_or_year(text: str, expected: str) -> None:
    assert ids(text) == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "선조를 모셨다.",
        "선조(先祖)를 모셨다.",
        "선종(禪宗)의 절이다.",
        "성덕대왕의 신종(神鍾)이라 부른다.",
        "영조척으로 잰 길이다.",
        "신라 태종 때의 일이다.",
        "고려 선조 때의 일이다.",
    ],
)
def test_a_temple_name_without_a_marker_is_not_a_king(text: str) -> None:
    assert [
        i for i in ids(text) if i.startswith("person:고려") or i.startswith("person:조선")
    ] == []


def test_only_the_first_name_of_a_list_has_the_country() -> None:
    assert ids("조선 시대 세종, 선조, 영조에 이르기까지") == ["person:조선 세종"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("선덕왕 3년(634)에 지었다.", "person:선덕여왕"),
        ("선덕왕 2년(781)에 지었다.", "person:선덕왕"),
        ("신라선덕왕 3년(634)에 지었다.", "person:선덕여왕"),
    ],
)
def test_the_year_tells_the_two_kings_of_one_name_apart(text: str, expected: str) -> None:
    assert ids(text) == [expected]


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("선덕왕 때 지었다.", "선덕왕"),
        ("신라 선덕왕 때 지었다.", "선덕왕"),
        ("선덕왕 4년(900)에 지었다.", "선덕왕"),
        ("태조 5년에 지었다.", "태조"),
        ("고려 정종 때 지었다.", "정종"),
    ],
)
def test_a_name_that_cannot_be_told_apart_is_counted_not_linked(text: str, name: str) -> None:
    matches = FINDER.find(text)

    assert (matches.occurrences, matches.ambiguous) == ((), (name,))


def test_the_year_is_attached_to_the_king_and_checked() -> None:
    [wrong] = FINDER.find("기념하여 1545년(중종 1년) 옮겼다.").occurrences
    [right] = FINDER.find("경덕왕 10년(751)에 세웠다.").occurrences
    [unknown] = FINDER.find("경덕왕 10년에 세웠다.").occurrences
    [no_year] = FINDER.find("경덕왕 때 세웠다.").occurrences

    assert (wrong.regnal, wrong.ok) == (Regnal(1, 1545), False)
    assert (right.regnal, right.ok) == (Regnal(10, 751), True)
    assert (unknown.regnal, unknown.ok) == (Regnal(10, None), None)
    assert (no_year.regnal, no_year.ok) == (None, None)

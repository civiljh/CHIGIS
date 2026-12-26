"""'왕 n년(서기)' 읽기와 검산. 문장은 모두 지어낸 것이다."""

import pytest

from chigis.graph.regnal import Regnal, fits_reign, read_regnal


def read(sentence: str, name: str) -> Regnal | None:
    start = sentence.index(name)
    return read_regnal(sentence, start, start + len(name))


@pytest.mark.parametrize(
    ("sentence", "name", "expected"),
    [
        ("경덕왕 10년(751)에 세웠다", "경덕왕", Regnal(10, 751)),
        ("선조(宣祖) 5년(1572)에 세웠다", "선조", Regnal(5, 1572)),
        ("정조正祖 22년1798에 창건", "정조", Regnal(22, 1798)),
        ("명종 2∼8년(1547∼1553)에 걸쳐", "명종", Regnal(2, 1547)),
        ("문무왕 원년(661)에 지었다", "문무왕", Regnal(1, 661)),
        ("문종 원년(1451년)에 둘레를", "문종", Regnal(1, 1451)),
        ("경덕왕 10년(751,辛卯)에 처음", "경덕왕", Regnal(10, 751)),
        ("선조 37년 (1604)에 부윤이", "선조", Regnal(37, 1604)),
        ("문무왕13년(673)", "문무왕", Regnal(13, 673)),
        ("탈해왕 4년(60)에 왕이", "탈해왕", Regnal(4, 60)),
        ("고종 9년(서기 1872)에", "고종", Regnal(9, 1872)),
        ("1573년(선조 6)에 옮겼다", "선조", Regnal(6, 1573)),
        ("1545년(중종 1년) 지금 자리에", "중종", Regnal(1, 1545)),
        ("1707년(숙종 33) 주민들이", "숙종", Regnal(33, 1707)),
        ("634년(선덕여왕 3년) 북쪽에", "선덕여왕", Regnal(3, 634)),
        ("1574년(조선 선조 7년)에", "선조", Regnal(7, 1574)),
        ("성종 13년 사마시에 합격", "성종", Regnal(13, None)),
        ("조선 영조 원년에", "영조", Regnal(1, None)),
    ],
)
def test_the_regnal_year_after_or_around_a_name(sentence: str, name: str, expected: Regnal) -> None:
    assert read(sentence, name) == expected


@pytest.mark.parametrize(
    ("sentence", "name"),
    [
        ("경덕왕 때에 세웠다", "경덕왕"),
        ("문무왕 5년간 다스렸다", "문무왕"),
        ("효소왕 3년 만에 완성", "효소왕"),
        ("선덕여왕 30년만에 짓게", "선덕여왕"),
        ("영조(재위 1724∼1776)", "영조"),
        ("진흥왕 90년대의 일", "진흥왕"),
        ("경덕왕의 10년(751)", "경덕왕"),
        ("경덕왕 0년(751)", "경덕왕"),
        ("1545년(지금의 중종 때)", "중종"),
    ],
)
def test_what_is_not_a_regnal_year(sentence: str, name: str) -> None:
    assert read(sentence, name) is None


@pytest.mark.parametrize(
    ("sentence", "name", "reign_start", "expected"),
    [
        ("경덕왕 10년(751)", "경덕왕", 742, True),
        ("1545년(중종 1년)", "중종", 1506, False),
        ("원년(661)인 문무왕", "문무왕", 661, None),
        ("문무왕 3년에", "문무왕", 661, None),
        ("혁거세 4년(-54)", "혁거세", -57, None),
    ],
)
def test_the_year_is_checked_against_the_first_year_of_the_reign(
    sentence: str, name: str, reign_start: int, expected: bool | None
) -> None:
    found = read(sentence, name)

    assert (None if found is None else fits_reign(reign_start, found)) is expected

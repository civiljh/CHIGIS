"""설명문의 '왕 n년(서기)'를 읽고 재위 연표로 검산한다.

처리하는 형태
- `경덕왕 10년(751)`, `선조(宣祖) 5년(1572)`, `정조正祖 22년1798`, `원년(1451년)`,
  `10년(751,辛卯)`, `37년 (1604)`, `2∼8년(1547∼1553)`(첫 해만)
- 거꾸로 적은 `1545년(중종 1년)`, `1707년(숙종 33)`. 괄호 안의 `년`은 빠져도 된다.

`10년간`, `3년 만에`처럼 기간을 뜻하는 것은 재위 연도로 읽지 않는다.
"""

import re
from dataclasses import dataclass
from typing import Final

HANJA: Final = r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]"
_GLOSS: Final = rf"(?:\s*[(（]\s*{HANJA}+\s*[)）]|\s*{HANJA}+)?"
_DASHES: Final = r"[∼~～〜\-–—]"
_NOT_A_PERIOD: Final = r"(?!\s*(?:간|만|동안|후|뒤|전|대))"

_FORWARD: Final = re.compile(
    rf"{_GLOSS}\s*(?:(?P<first>원)년|(?P<number>\d{{1,2}})"
    rf"(?:\s*{_DASHES}\s*\d{{1,2}})?\s*년){_NOT_A_PERIOD}"
)
_YEAR_IN_PARENTHESES: Final = re.compile(
    rf"\s*[(（]\s*(?:서기\s*)?(?P<year>\d{{1,4}})\s*(?:년)?"
    rf"(?=\s*(?:[)）,，·.]|{_DASHES}))"
)
_YEAR_ATTACHED: Final = re.compile(r"(?P<year>\d{3,4})(?![\d,])")
_BEFORE_REVERSED: Final = re.compile(
    r"(?P<year>\d{3,4})\s*년\s*[(（]\s*(?:(?:신라|통일신라|고려|조선)\s*)?$"
)
_AFTER_REVERSED: Final = re.compile(
    rf"{_GLOSS}\s*(?:(?P<first>원)년|(?P<number>\d{{1,2}})\s*(?:년)?)(?=\s*[)）,，])"
)


@dataclass(frozen=True)
class Regnal:
    """글의 재위 연도. `year`는 글에 함께 적힌 서기이며 없으면 None이다."""

    regnal_year: int
    year: int | None


def _number(match: re.Match[str]) -> int:
    return 1 if match["first"] else int(match["number"])


def _reversed(sentence: str, start: int, end: int) -> Regnal | None:
    before = _BEFORE_REVERSED.search(sentence, 0, start)
    after = _AFTER_REVERSED.match(sentence, end)
    if before is None or after is None:
        return None
    return Regnal(_number(after), int(before["year"]))


def _forward(sentence: str, end: int) -> Regnal | None:
    found = _FORWARD.match(sentence, end)
    if found is None or _number(found) == 0:
        return None
    year = _YEAR_IN_PARENTHESES.match(sentence, found.end()) or _YEAR_ATTACHED.match(
        sentence, found.end()
    )
    return Regnal(_number(found), None if year is None else int(year["year"]))


def read_regnal(sentence: str, start: int, end: int) -> Regnal | None:
    """`sentence[start:end]`에 있는 임금 이름에 붙은 재위 연도. 없으면 None."""
    # `1545년(중종 1년)`은 뒤만 보면 서기가 없는 `1년`이므로 거꾸로 적은 것을 먼저 본다.
    return _reversed(sentence, start, end) or _forward(sentence, end)


def fits_reign(reign_start: int, regnal: Regnal) -> bool | None:
    """원년이 `reign_start`일 때 글의 서기가 맞는가. 서기가 없으면 None."""
    if regnal.year is None:
        return None
    return reign_start + regnal.regnal_year - 1 == regnal.year

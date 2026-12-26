"""설명문(HTML 조각)을 글로 바꾸고 문장으로 나눈다.

지우는 것은 실제 설명문에 있는 HTML 태그(`b`, `br`)뿐이다. `<고려사>`, `<崔應賢>`처럼 글의 일부인
꺾쇠는 남긴다. `&lt;br/&gt;`처럼 문자 참조로 적은 태그도 있어 문자 참조를 푼 뒤에 한 번 더 지운다.
"""

import html
import re
import unicodedata
from typing import Final

_BREAK: Final = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_BOLD: Final = re.compile(r"<\s*/?\s*b\s*>", re.IGNORECASE)
# 마침표는 뒤에 공백이나 끝이 올 때만 문장의 끝이다(`10.29m`는 나누지 않는다).
_SENTENCE_END: Final = re.compile(r"(?<=\.)(?=\s|$)")


def _drop_tags(markup: str) -> str:
    return _BOLD.sub("", _BREAK.sub("\n", markup))


def plain_text(markup: str) -> str:
    """태그를 지우고 문자 참조를 풀어 NFC로 맞춘다. 줄바꿈 태그는 줄바꿈이 된다."""
    return unicodedata.normalize("NFC", _drop_tags(html.unescape(_drop_tags(markup))))


def clean_line(line: str) -> str:
    """탭·전각 공백을 포함한 공백을 하나로 줄이고 앞뒤 공백을 없앤다."""
    return " ".join(line.split())


def sentences(markup: str) -> list[str]:
    """줄바꿈과 마침표에서 나눈 문장. 글은 원문 그대로이고 공백만 정리하며, 빈 문장은 버린다."""
    found = []
    for line in plain_text(markup).splitlines():
        for part in _SENTENCE_END.split(line):
            cleaned = clean_line(part)
            if cleaned:
                found.append(cleaned)
    return found

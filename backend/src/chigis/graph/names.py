"""닫힌 사전의 이름을 글에서 찾는다. 이름을 인정하는 규칙 표는 모두 이 파일에 있다.

글을 한글이 이어진 덩어리로 나눠, 덩어리의 앞부분(접두어를 뺀 자리도)이 이름과 같은지 본다.
같은 자리에서는 긴 이름이 이기며, 그 이름이 규칙에 맞지 않아도 짧은 이름으로 다시 찾지 않는다.
"""

import re
from dataclasses import dataclass
from typing import Final, Literal

from chigis.graph.dictionary import KING_ROLE, TEMPLE_NAME_RULE, Dictionary, Entry, Form
from chigis.graph.regnal import HANJA, Regnal, fits_reign, read_regnal

Category = Literal["king", "person", "temple", "text"]


def _words(line: str) -> list[str]:
    return line.split()


# 조사표. 이름 뒤에 남는 글자는 이 가운데 하나(빈 것 포함)이거나, 아래 말에 이 조사가 붙은
# 것이어야 한다. 조사를 이어 붙이는 규칙을 두면 `김양도가`가 `도`+`가`로 읽혀 김양이 되므로,
# 겹친 조사도 통째로 적는다.
PARTICLES: Final[frozenset[str]] = frozenset(
    {
        "",
        *_words("은 는 이 가 을 를 의 에 에서 에게 께 과 와 로 으로 도 만 까지 부터 이나 나"),
        *_words("이며 이고 이다 이라 라 라고 이라고 인 이었다 였다 이었던 였던 이었고 였고"),
        *_words("이었으며 였으며 이었으나 였으나 이란 란 라는 이라는"),
        *_words("에는 에도 에만 에서는 에서도 에서의 에서부터 에게는 에게도 에게서 께서 께서는"),
        *_words("로는 으로는 로도 으로도 로써 으로써 로서 으로서 로부터 으로부터 로의 으로의"),
        *_words("과는 와는 과의 와의 과도 와도 까지의 까지는 부터의 부터는 만의 만이 만은"),
    }
)
KING_SUFFIXES: Final = ("릉", "능", "때", "대", "시대", "재위", "연간", "년간")
# `묘`는 존칭이 아니지만 유산 이름 `김유신묘`·`김인문묘`·`김양묘`를 잇기 위해 함께 둔다.
HONORIFICS: Final = (
    "대사",
    "법사",
    "율사",
    "국사",
    "화상",
    "스님",
    "선생",
    "장군",
    "공",
    "부인",
    "왕후",
    "태자",
    "묘",
)
# 절 이름 뒤에는 무엇이 와도 되지만 `상`은 안 된다(`신선사상`은 사상의 이야기다).
TEMPLE_REJECTED_START: Final = "상"
# 절 이름을 품고 있지만 절이 아닌 낱말. 그 자리의 글이 이 낱말로 시작하면 뒤에 무엇이 와도 이름으로
# 보지 않는다. 바로 뒤에 한자 `寺域`을 적었으면(`불국사역(佛國寺域)`) 절의 터이므로 절로 본다.
NOT_TEMPLE_WORDS: Final = ("불국사역",)
_TEMPLE_GROUNDS: Final = re.compile(rf"\s*[(（]?\s*{HANJA}*寺域")

DYNASTY_WORDS: Final = {
    "신라": "신라",
    "신라시대": "신라",
    "통일신라": "신라",
    "통일신라시대": "신라",
    "고려": "고려",
    "고려시대": "고려",
    "고려조": "고려",
    "고려왕조": "고려",
    "조선": "조선",
    "조선시대": "조선",
    "조선조": "조선",
    "조선왕조": "조선",
}
# 묘호 앞에 붙으면 다른 나라 임금이다.
FOREIGN_WORDS: Final = frozenset({"당", "당나라", "송", "명", "청", "원"})

# 묘호의 한자. 뒤에 적은 한자로 임금임을 알아볼 때 쓴다. 아무 한자나 인정하면 `선조(先祖)`,
# `선종(禪宗)`처럼 소리만 같은 낱말이 임금이 된다.
TEMPLE_NAME_HANJA: Final[dict[str, tuple[str, ...]]] = {
    "태조": ("太祖",),
    "혜종": ("惠宗",),
    "정종": ("定宗", "靖宗"),
    "광종": ("光宗",),
    "경종": ("景宗",),
    "성종": ("成宗",),
    "목종": ("穆宗",),
    "현종": ("顯宗",),
    "덕종": ("德宗",),
    "문종": ("文宗",),
    "순종": ("順宗", "純宗"),
    "선종": ("宣宗",),
    "헌종": ("獻宗", "憲宗"),
    "숙종": ("肅宗",),
    "예종": ("睿宗",),
    "인종": ("仁宗",),
    "의종": ("毅宗",),
    "명종": ("明宗",),
    "신종": ("神宗",),
    "희종": ("熙宗",),
    "강종": ("康宗",),
    "고종": ("高宗",),
    "원종": ("元宗",),
    "태종": ("太宗",),
    "세종": ("世宗",),
    "단종": ("端宗",),
    "세조": ("世祖",),
    "연산군": ("燕山君",),
    "중종": ("中宗",),
    "선조": ("宣祖",),
    "광해군": ("光海君",),
    "인조": ("仁祖",),
    "효종": ("孝宗",),
    "영조": ("英祖",),
    "정조": ("正祖",),
    "순조": ("純祖",),
    "철종": ("哲宗",),
}

_HANGUL: Final = re.compile(r"[가-힣]+")
_HANGUL_AT_END: Final = re.compile(r"[가-힣]+$")
_AMBIGUOUS: Final = "ambiguous"


@dataclass(frozen=True)
class Occurrence:
    """글에서 인정한 이름 하나. `start`·`end`는 그 글의 글자 위치다."""

    entity_id: str
    start: int
    end: int
    regnal: Regnal | None = None
    ok: bool | None = None


@dataclass(frozen=True)
class Matches:
    occurrences: tuple[Occurrence, ...]
    ambiguous: tuple[str, ...]  # 누구인지 가를 수 없어 버린 이름(글에 적힌 모양, 나온 만큼)


def category_of(entry: Entry) -> Category:
    if entry.kind == "person" and entry.role == KING_ROLE:
        return "king"
    return entry.kind


def suffix_allowed(category: Category, tail: str) -> bool:
    """이름 뒤에 이어지는 한글 `tail`이 그 종류의 이름에 붙을 수 있는가."""
    if category == "text":
        return True
    if category == "temple":
        return not tail.startswith(TEMPLE_REJECTED_START)
    if tail in PARTICLES:
        return True
    endings = KING_SUFFIXES if category == "king" else HONORIFICS
    return any(tail.startswith(e) and tail[len(e) :] in PARTICLES for e in endings)


def _word_before(text: str, position: int) -> str:
    """이름 바로 앞의 한글 낱말(사이에 공백만 있을 때). `조선 시대`는 붙여서 돌려준다."""
    head = text[:position].rstrip()
    found = _HANGUL_AT_END.search(head)
    if found is None:
        return ""
    if found.group() == "시대":
        previous = _HANGUL_AT_END.search(head[: found.start()].rstrip())
        if previous is not None:
            return previous.group() + found.group()
    return found.group()


def _has_temple_name_hanja(name: str, text: str, end: int) -> bool:
    rest = text[end:].lstrip().removeprefix("(").removeprefix("（").lstrip()
    return rest.startswith(TEMPLE_NAME_HANJA.get(name, ()))


def _context_holds(form: Form, text: str) -> bool:
    return form.context is None or any(word in text for word in form.context)


def _is_other_word(text: str, position: int) -> bool:
    return any(
        text.startswith(word, position) and not _TEMPLE_GROUNDS.match(text, position + len(word))
        for word in NOT_TEMPLE_WORDS
    )


class NameFinder:
    def __init__(self, dictionary: Dictionary) -> None:
        self._prefixes = dictionary.prefixes
        self._forms: dict[str, list[tuple[Entry, Form]]] = {}
        for entry in dictionary.entities:
            for form in entry.forms:
                self._forms.setdefault(form.text, []).append((entry, form))
        self._lengths = sorted({len(text) for text in self._forms}, reverse=True)

    def find(self, text: str) -> Matches:
        """`text`(문장이나 유산 이름)에서 인정하는 이름과, 가를 수 없어 버린 이름."""
        occurrences: list[Occurrence] = []
        ambiguous: list[str] = []
        consumed = 0
        for run in _HANGUL.finditer(text):
            if run.start() < consumed:  # `태종 무열왕`처럼 띄어 쓴 이름의 뒷덩어리
                continue
            hit = self._longest(text, run.start(), run.group())
            if hit is None:
                continue
            position, name = hit
            found = self._judge(text, position, name)
            if found == _AMBIGUOUS:
                ambiguous.append(name)
            elif isinstance(found, Occurrence):
                occurrences.append(found)
                consumed = found.end
        return Matches(tuple(occurrences), tuple(ambiguous))

    def _longest(self, text: str, start: int, run: str) -> tuple[int, str] | None:
        """덩어리 앞(없으면 접두어 바로 뒤)에서 시작하는 가장 긴 이름과 그 위치."""
        offsets = [len(p) for p in self._prefixes if run.startswith(p) and len(run) > len(p)]
        for offset in (0, *offsets):
            position = start + offset
            for length in self._lengths:
                name = text[position : position + length]
                if name in self._forms:
                    return position, name
        return None

    def _judge(self, text: str, position: int, name: str) -> Occurrence | str | None:
        if _is_other_word(text, position):
            return None
        end = position + len(name)
        rest = _HANGUL.match(text, end)
        tail = rest.group() if rest else ""
        candidates = [
            (entry, form)
            for entry, form in self._forms[name]
            if suffix_allowed(category_of(entry), tail) and _context_holds(form, text)
        ]
        if not candidates:
            return None
        word = _word_before(text, position)
        dynasty = DYNASTY_WORDS.get(word)
        regnal = read_regnal(text, position, end)
        entries = [entry for entry, _ in candidates]
        if any(form.rule == TEMPLE_NAME_RULE for _, form in candidates):
            if word in FOREIGN_WORDS:
                return None
            # 나라 이름, 묘호의 한자, 재위 연도 가운데 하나도 없으면 임금으로 보지 않는다.
            if dynasty is None and regnal is None and not _has_temple_name_hanja(name, text, end):
                return None
            if dynasty is not None:
                entries = [e for e in entries if e.dynasty == dynasty]
                if not entries:
                    return None
        elif dynasty is not None and len(entries) > 1:
            entries = [e for e in entries if e.dynasty == dynasty] or entries
        if len(entries) > 1 and regnal is not None:
            fitting = [
                e
                for e in entries
                if e.reign_start is not None and fits_reign(e.reign_start, regnal)
            ]
            if len(fitting) == 1:
                entries = fitting
        if len(entries) > 1:
            return _AMBIGUOUS
        entry = entries[0]
        if entry.reign_start is None or regnal is None:
            return Occurrence(entry.id, position, end)
        return Occurrence(entry.id, position, end, regnal, fits_reign(entry.reign_start, regnal))

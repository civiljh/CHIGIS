"""한국어 문장 틀과 영어 틀로 문장을 옮긴다.

한국어 틀의 `{이름}`은 수(부호·천 단위 쉼표·소수 포함), `{이름:종류}`는 말이다.

- `numbers`: `·`로 이은 수. "0·2·3·5"는 "0, 2, 3 and 5"가 된다
- `text`, `code`, `column`, `roadkey`: 파일 이름·코드·열 이름처럼 그대로 옮기는 말(한글이 없다)
- `phrase`: 다시 옮기는 말
- `list`: `, `로 이은 항목을 하나씩 옮긴다
- 그 밖: 낱말표(`vocabularies`)에 있는 말

영어 틀에는 `{이름}`과 수가 1인지에 따라 고르는 `{이름|하나|여럿}`을 쓴다.
음수의 `-`는 `−`로 적는다.
문장이 둘 이상인 글은 통째로 맞는 틀이 없으면 문장마다 옮겨 이어 붙인다. 한 문장이라도 옮기지
못하면 글 전체를 옮기지 않는다(한국어와 영어가 섞이지 않게 한다).
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

HANGUL: Final = re.compile(r"[가-힣ㄱ-ㅎㅏ-ㅣ]")
# 부호(+, -, U+2212)·천 단위 쉼표·소수가 있는 수
NUMBER: Final = r"[+\-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"

_NUMBER_RE: Final = re.compile(NUMBER)
_KOREAN_SLOT: Final = re.compile(r"\{([a-z][a-z0-9_]*)(?::([a-z]+))?\}")
_ENGLISH_SLOT: Final = re.compile(r"\{([a-z][a-z0-9_]*)(?:\|([^{}|]*)\|([^{}|]*))?\}")
_SENTENCE_BREAK: Final = re.compile(r"(?<=\.)\s+")
_NO_HANGUL: Final = r"[^가-힣ㄱ-ㅎㅏ-ㅣ]+?"
_BUILTIN_PATTERNS: Final[Mapping[str, str]] = {
    "": NUMBER,
    "numbers": rf"(?:{NUMBER})(?:·(?:{NUMBER}))*",
    "text": _NO_HANGUL,
    "code": r"\d{17}|\?",
    "column": r"[A-Za-z_][A-Za-z0-9_]*",
    "roadkey": r"\d+ \d+-\d+",
    "phrase": r".+?",
    "list": r".+?",
}


def has_hangul(text: str) -> bool:
    return HANGUL.search(text) is not None


def skeleton(text: str) -> str:
    """수를 `#`로 바꾼 뼈대. 수만 다른 문장은 뼈대가 같다."""
    return _NUMBER_RE.sub("#", text)


@dataclass(frozen=True)
class Template:
    korean: str
    english: str
    slots: Mapping[str, str]  # 이름 → 종류("" = 수)
    pattern: re.Pattern[str]


def compile_template(
    korean: str, english: str, vocabularies: Mapping[str, Mapping[str, str]]
) -> Template:
    """틀 한 쌍을 만든다. 모르는 종류의 자리가 있거나 영어 틀의 자리가 다르면 ValueError."""
    slots: dict[str, str] = {}
    pieces: list[str] = []
    position = 0
    for found in _KOREAN_SLOT.finditer(korean):
        name, kind = found.group(1), found.group(2) or ""
        if name in slots:
            raise ValueError(f"자리 이름이 겹칩니다: {korean}")
        slots[name] = kind
        if kind in _BUILTIN_PATTERNS:
            pattern = _BUILTIN_PATTERNS[kind]
        elif kind in vocabularies:
            words = sorted(vocabularies[kind], key=len, reverse=True)
            pattern = "|".join(re.escape(word) for word in words)
        else:
            raise ValueError(f"모르는 종류의 자리가 있습니다: {korean}")
        pieces.append(re.escape(korean[position : found.start()]))
        pieces.append(f"(?P<{name}>{pattern})")
        position = found.end()
    pieces.append(re.escape(korean[position:]))
    used = {found.group(1) for found in _ENGLISH_SLOT.finditer(english)}
    if used != slots.keys():
        raise ValueError(f"영어 틀의 자리가 한국어 틀과 다릅니다: {korean} / {english}")
    return Template(korean, english, slots, re.compile("".join(pieces)))


def _minus(number: str) -> str:
    return f"−{number[1:]}" if number.startswith("-") else number


def _and_list(items: Sequence[str]) -> str:
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


class Phrasebook:
    """틀 모음. `vocabularies`는 `{이름:종류}`의 낱말표(한국어 → 영어)다."""

    def __init__(
        self,
        phrases: Iterable[tuple[str, str]],
        vocabularies: Mapping[str, Mapping[str, str]],
    ) -> None:
        self._vocabularies = vocabularies
        self._exact: dict[str, str] = {}
        self._by_skeleton: defaultdict[str, list[Template]] = defaultdict(list)
        self._worded: list[Template] = []
        seen: set[str] = set()
        for korean, english in phrases:
            if korean in seen:
                raise ValueError(f"같은 한국어 틀이 두 번 있습니다: {korean}")
            seen.add(korean)
            template = compile_template(korean, english, vocabularies)
            kinds = set(template.slots.values())
            if not kinds:
                self._exact[korean] = english
            elif kinds == {""}:
                placed = _KOREAN_SLOT.sub("0", korean)
                self._by_skeleton[skeleton(placed)].append(template)
            else:
                self._worded.append(template)

    def translate(self, text: str) -> str | None:
        """영어 글. 한글이 없으면 그대로, 옮길 틀이 없으면 None."""
        if not has_hangul(text):
            return text
        whole = self._match(text)
        if whole is not None:
            return whole
        sentences = _SENTENCE_BREAK.split(text)
        if len(sentences) < 2:
            return None
        english: list[str] = []
        for sentence in sentences:
            translated = self._match(sentence) if has_hangul(sentence) else sentence
            if translated is None:
                return None
            english.append(translated)
        return " ".join(english)

    def matching_templates(self, sentence: str) -> list[str]:
        """이 문장에 맞는 한국어 틀. 틀끼리 겹치지 않는지 시험할 때 쓴다."""
        found = [sentence] if sentence in self._exact else []
        return found + [
            template.korean
            for template in (*self._by_skeleton.get(skeleton(sentence), ()), *self._worded)
            if self._fill(template, sentence) is not None
        ]

    def _match(self, sentence: str) -> str | None:
        exact = self._exact.get(sentence)
        if exact is not None:
            return exact
        for template in (*self._by_skeleton.get(skeleton(sentence), ()), *self._worded):
            filled = self._fill(template, sentence)
            if filled is not None:
                return filled
        return None

    def _fill(self, template: Template, sentence: str) -> str | None:
        found = template.pattern.fullmatch(sentence)
        if found is None:
            return None
        values: dict[str, str] = {}
        for name, kind in template.slots.items():
            value = self._value(kind, found.group(name))
            if value is None:
                return None
            values[name] = value

        def write(slot: re.Match[str]) -> str:
            name, one, many = slot.groups()
            value = values[name]
            if one is None:
                return value
            return str(one if value == "1" else many)

        return _ENGLISH_SLOT.sub(write, template.english)

    def _value(self, kind: str, korean: str) -> str | None:
        if kind in ("", "numbers"):
            signed = [_minus(number) for number in korean.split("·")]
            return signed[0] if kind == "" else _and_list(signed)
        if kind in ("text", "code", "column", "roadkey"):
            return korean
        if kind == "phrase":
            return self.translate(korean)
        if kind == "list":
            translated = [self.translate(item) for item in korean.split(", ")]
            items = [item for item in translated if item is not None]
            if len(items) < len(translated):
                return None
            return ("; " if any("," in item for item in items) else ", ").join(items)
        return self._vocabularies[kind].get(korean)

"""영어판 시험 도우미: 남은 한글 찾기, 두 언어의 수 견주기, 시험용 인공 낱말의 번역.

`SYNTHETIC_*`는 시험용 인공 자료(`tests.store.support`, `tests.zone.support`)에만 있는 말이다.
실제 유산의 이름이나 실제 자료의 문장이 아니다.
"""

import re
from collections import Counter
from typing import Any, Final

import pytest

from chigis.i18n import names, rules
from chigis.i18n.phrasebook import all_phrases, vocabularies
from chigis.i18n.templates import Phrasebook, has_hangul

_NUMBER: Final = re.compile(r"(?<![\d.])-?\d+(?:\.\d+)?")
# 영어 응답에서도 한국어를 그대로 두는 자리: 원래 이름, 법령 주소, 사용자가 붙인 구역 이름, 식별자,
# 국가유산청 설명 원문, 검사 값의 레이어 이름(사전의 키)
_KEEP: Final = re.compile(
    r"\.name_ko$|\.url$|^zone\.name$|\.id$|^result\.mentions\[\]\.entity$"
    r"|^result\.sentences\.|\.value\.<key>$"
)
# 항목이 주소(도로 이름)인 품질 검사
_ADDRESS_CHECKS: Final = frozenset({"roads_named"})

SYNTHETIC_HERITAGE: Final = {
    "시험용 사적 1": "Test Historic Site 1",
    "시험용 보물 2": "Test Treasure 2",
    "시험용 천연기념물 3": "Test Natural Monument 3",
    **{f"시험용 유산 S{number}": f"Test heritage S{number}" for number in range(1, 10)},
}
SYNTHETIC_ERAS: Final = {"시험 시대": "Test era"}
SYNTHETIC_TERMS: Final = {"시험용 종목": "Test designation"}
# `tests.store.support`의 인공 결과에 있는 문장
SYNTHETIC_WORLD_PHRASES: Final = [
    ("시험용 범위", "Test area"),
    ("시험용 종합 위험도 설명", "Test description of overall risk"),
    ("시험용 데이터 신뢰도 설명", "Test description of data confidence"),
    ("시험용 예측 불확실성 설명", "Test description of prediction uncertainty"),
    ("시험용 해석 문장", "Test finding"),
    ("시험용 주의 문장", "Test caveat"),
    ("시험용 한계 문장 하나.", "First test limitation."),
    ("시험용 한계 문장 둘.", "Second test limitation."),
    ("시험용 경계", "Test boundary"),
    ("시험용 속성", "Test attributes"),
    ("출처: 시험용 기관", "Source: test organization"),
    ("시험용 기관", "Test organization"),
    ("시험용 연구", "Test study"),
    ("시험용 이유: 지질 자료가 없다.", "Test reason: there is no geology data."),
    ("시험용 이유: 토양 자료가 없다.", "Test reason: there is no soil data."),
    # `tests.zone.support.make_context`의 한계 문장
    ("시험용 자료의 한계 문장이다.", "A limitation of the test data."),
]


def numbers(text: str) -> Counter[str]:
    """글에 있는 수. "3만"은 30000, 천 단위 쉼표는 없애고, U+2212는 빼기로 본다."""
    text = re.sub(r"(\d+)만", lambda found: str(int(found.group(1)) * 10_000), text)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return Counter(_NUMBER.findall(text.replace("−", "-")))


def assert_same_numbers(korean: str, english: str) -> None:
    """한국어 글의 수가 영어 글에도 모두 있는지 확인한다."""
    missing = numbers(korean) - numbers(english)
    assert not missing, f"영어에 없는 수 {dict(missing)}: {korean!r} / {english!r}"


def assert_english(korean: str, english: str | None) -> str:
    assert english is not None, f"영어로 옮기지 못했습니다: {korean!r}"
    assert not has_hangul(english), f"한글이 남았습니다: {english!r}"
    assert_same_numbers(korean, english)
    return english


def untranslated(document: Any, path: str = "") -> list[tuple[str, str]]:
    """영어 응답에 남은 한글의 (자리, 글). 그대로 두는 자리는 뺀다. 사전의 키도 본다."""
    if isinstance(document, dict):
        found: list[tuple[str, str]] = []
        for key, value in document.items():
            if has_hangul(key) and not _KEEP.search(f"{path}.<key>"):
                found.append((f"{path}.<key>", key))
            if key == "items" and document.get("check_id") in _ADDRESS_CHECKS:
                continue
            found += untranslated(value, f"{path}.{key}" if path else key)
        return found
    if isinstance(document, list):
        return [item for entry in document for item in untranslated(entry, f"{path}[]")]
    if isinstance(document, str) and has_hangul(document) and not _KEEP.search(path):
        return [(path, document)]
    return []


def use_synthetic_english(
    monkeypatch: pytest.MonkeyPatch, phrases: list[tuple[str, str]] | None = None
) -> None:
    """시험용 인공 낱말과 문장을 번역 표에 더한다. 시험이 끝나면 되돌린다."""
    for table, words in (
        (names.heritage_names(), SYNTHETIC_HERITAGE),
        (names.era_names(), SYNTHETIC_ERAS),
        (names.term_names(), SYNTHETIC_TERMS),
    ):
        for korean, english in words.items():
            monkeypatch.setitem(table, korean, english)
    book = Phrasebook([*all_phrases(), *(phrases or [])], vocabularies())
    monkeypatch.setattr(rules, "phrasebook", lambda: book)

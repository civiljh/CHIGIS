"""문장 틀 모음: 모두 읽히고, 뜻이 겹치지 않으며, 코드의 고정 문장이 빠지지 않았는지."""

import re
from types import ModuleType
from typing import Final

import pytest

from chigis import errors
from chigis.api import (
    addresses,
    alternatives,
    analysis,
    cell_detail,
    cells,
    embedding,
    georef,
    graph,
    heritage_names,
    history,
    laws,
    literature,
    meta,
    oldmap,
    runs,
    terrain,
    tiles,
    timeline,
)
from chigis.georef import fit, transforms
from chigis.i18n.names import CLASS_LABELS, term_names
from chigis.i18n.phrasebook import all_phrases, phrasebook, vocabularies
from chigis.i18n.templates import has_hangul
from chigis.risk.levels import LEVEL_LABELS
from chigis.zone import designation, geometry
from chigis.zone import errors as zone_errors
from tests.i18n.support import assert_english, assert_same_numbers

_SLOT: Final = re.compile(r"\{[^{}]*\}")
# 자리의 종류별 보기 값
_SAMPLES: Final = {
    "": "7",
    "numbers": "0·2",
    "text": "sample.csv",
    "code": "12345678901234567",
    "column": "area_attr_m2",
    "roadkey": "1234 5-6",
    "phrase": "좌표계를 알 수 없습니다",
    "list": "XGBoost, 두 모델의 평균",
}
_MESSAGE_NAME: Final = re.compile(r"MESSAGE|REASON|^NOTE$")
# 응답에 실리는 고정 문장을 가진 모듈(`/api/v1`)
_MODULES: Final[tuple[ModuleType, ...]] = (
    errors,
    zone_errors,
    geometry,
    addresses,
    alternatives,
    analysis,
    cell_detail,
    cells,
    embedding,
    georef,
    graph,
    heritage_names,
    history,
    laws,
    literature,
    meta,
    oldmap,
    runs,
    terrain,
    tiles,
    timeline,
)


def _sample(korean: str) -> str:
    """틀의 자리를 보기 값으로 채운 한국어 문장."""

    def fill(slot: re.Match[str]) -> str:
        _, _, kind = slot.group(0)[1:-1].partition(":")
        if kind in _SAMPLES:
            return _SAMPLES[kind]
        return next(iter(vocabularies()[kind]))

    return _SLOT.sub(fill, korean)


def _constants() -> list[str]:
    found = []
    for module in _MODULES:
        for name, value in vars(module).items():
            if _MESSAGE_NAME.search(name) and isinstance(value, str) and has_hangul(value):
                found.append(value)
    found += [text for _, text in geometry._REASONS]
    found += [
        fit.OUT_OF_RANGE,
        fit.OUTSIDE_SHEET,
        fit.TOO_FAR,
        transforms.ON_A_LINE,
        transforms.LOPSIDED,
        transforms.UNSOLVABLE,
        transforms.TOO_FEW.format(need=6, have=1),
        geometry.REASON_TOO_MANY_VERTICES,
    ]
    return found


def test_the_phrase_files_load() -> None:
    phrases = all_phrases()
    assert len(phrases) > 300
    phrasebook()  # 같은 한국어 틀이나 맞지 않는 자리가 있으면 ValueError


@pytest.mark.parametrize(("korean", "english"), all_phrases())
def test_each_template_keeps_its_numbers_and_writes_english(korean: str, english: str) -> None:
    assert not has_hangul(english)
    assert_same_numbers(_SLOT.sub("", korean), _SLOT.sub("", english))
    sample = _sample(korean)
    # 다른 틀과 겹치면 어느 영어가 나올지 순서에 달려 버린다.
    assert phrasebook().matching_templates(sample) == [korean]
    assert_english(sample, phrasebook().translate(sample))


@pytest.mark.parametrize("message", _constants())
def test_every_fixed_message_has_english(message: str) -> None:
    assert_english(message, phrasebook().translate(message))


def test_every_known_designation_has_an_english_term() -> None:
    assert not set(designation._KIND_BY_DESIGNATION) - set(term_names())


def test_class_labels_are_the_labels_of_the_analysis() -> None:
    assert tuple(CLASS_LABELS) == LEVEL_LABELS

"""국가유산청 분류에서 유형을 정하는 규칙(ADR-0004 표)과 자연유산 판정."""

import pytest

from chigis.risk.heritage_types import (
    NATURAL_DESIGNATIONS,
    TYPE_COMPONENTS,
    TYPE_ORDER,
    HeritageType,
    classify_heritage,
    classify_with_reason,
    is_natural_heritage,
)
from chigis.risk.params import Component


@pytest.mark.parametrize(
    ("mid", "minor", "expected"),
    [
        ("무덤", "무덤", HeritageType.TOMB),
        ("무덤", "왕실무덤", HeritageType.TOMB),
        ("무덤", None, HeritageType.TOMB),
        ("불교조각", "석조", HeritageType.BUDDHIST),
        ("종교신앙", "불교", HeritageType.BUDDHIST),
        ("정치국방", "성", HeritageType.FORTRESS),
        ("정치국방", "궁궐·관아", HeritageType.FORTRESS),
    ],
)
def test_named_middle_categories_map_to_their_type(
    mid: str, minor: str | None, expected: HeritageType
) -> None:
    assert classify_heritage(mid, minor) is expected


@pytest.mark.parametrize(
    ("mid", "minor"),
    [
        ("종교신앙", "구비전승지"),
        ("종교신앙", "민족종교"),
        ("종교신앙", None),
        ("주거생활", "주거건축"),
        ("교육문화", "교육기관"),
        ("교통통신", "교통"),
        ("산업생산", "농업"),
        ("유물산포지유적산포지", "유적분포지"),
        ("인물사건", "인물기념"),
        ("일반조각", "암벽조각"),
        ("기타종교조각", "유교조각"),
        ("서각류", "금석각류"),
        ("과학기술", "천문지리기구"),
        ("기타", "산업시설"),
        ("처음 보는 중분류", None),
    ],
)
def test_everything_else_goes_to_living_and_says_so(mid: str, minor: str | None) -> None:
    kind, reason = classify_with_reason(mid, minor)

    assert kind is HeritageType.LIVING
    assert "규칙에 없는" in reason


@pytest.mark.parametrize("mid", [None, "", "   "])
def test_empty_middle_category_is_never_guessed(mid: str | None) -> None:
    kind, reason = classify_with_reason(mid, "불교")

    assert kind is None
    assert "비어" in reason
    assert classify_heritage(mid, "무덤") is None


def test_surrounding_whitespace_is_ignored() -> None:
    assert classify_heritage(" 무덤 ", None) is HeritageType.TOMB
    assert classify_heritage("종교신앙", " 불교 ") is HeritageType.BUDDHIST


def test_buddhism_needs_both_religion_middle_category_and_buddhism_minor() -> None:
    assert classify_heritage("종교신앙", "불교") is HeritageType.BUDDHIST
    assert classify_heritage("주거생활", "불교") is HeritageType.LIVING


@pytest.mark.parametrize("designation", sorted(NATURAL_DESIGNATIONS))
def test_natural_designations_are_natural(designation: str) -> None:
    assert is_natural_heritage(designation, "유적건조물")
    assert is_natural_heritage(designation, None)


def test_natural_major_category_is_natural_even_with_other_designation() -> None:
    assert is_natural_heritage("시도기념물", "자연유산")
    assert not is_natural_heritage("시도기념물", "유적건조물")
    assert not is_natural_heritage("사적", None)
    assert not is_natural_heritage(None, None)


def test_type_order_names_and_components() -> None:
    assert [t.value for t in TYPE_ORDER] == ["tomb", "buddhist", "fortress", "living"]
    assert set(TYPE_COMPONENTS) == set(TYPE_ORDER)
    # 입지 규칙은 생활·생산·기타에만 쓴다.
    with_rule = [t for t in TYPE_ORDER if Component.RULE in TYPE_COMPONENTS[t]]
    assert with_rule == [HeritageType.LIVING]
    for components in TYPE_COMPONENTS.values():
        assert Component.PROXIMITY in components

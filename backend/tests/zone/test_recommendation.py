"""조사 우선순위 의견(ADR-0006): 네 줄의 순서, 25%·50% 경계, 자료 부족 보충 문장."""

from collections.abc import Sequence
from typing import Any, cast

import pytest

from chigis.zone.context import MetricKey
from chigis.zone.heritage import SiteRef
from chigis.zone.models import ClassArea, ClassDefinition, Recommendation
from chigis.zone.recommendation import recommend, weak_rows_tenths
from chigis.zone.stats import class_percents
from tests.zone.support import LABELS, assert_no_assertions, make_classes

LAND = 10_000.0
CLASSES = cast("dict[MetricKey, list[ClassDefinition]]", make_classes())
SITE = SiteRef(code="T1", name="시험용 유산 T1", designation="사적", distance_m=0.0)


def table(*areas: float) -> list[ClassArea]:
    """1–5등급의 면적으로 만든 응답의 등급표. 비율은 서버와 같은 방법으로 맞춘다."""
    percents = class_percents(areas, sum(areas))
    return [
        ClassArea(level=level, label=label, area_m2=area, percent=percent)
        for level, (label, area, percent) in enumerate(
            zip(LABELS, areas, percents, strict=True), start=1
        )
    ]


def advise(
    *,
    high: float = 0.0,
    middle: float | None = None,
    weak: float = 0.0,
    overlapping: tuple[SiteRef, ...] = (),
    land: float = LAND,
) -> Recommendation:
    at_least_middle = high if middle is None else middle
    return recommend(
        overlapping=overlapping,
        risk_classes=table(land - at_least_middle, 0.0, at_least_middle - high, high, 0.0),
        analyzed_m2=land,
        weak_m2=weak,
        weak_rows=None,
        classes=CLASSES,
    )


def test_an_overlap_comes_before_every_other_line() -> None:
    result = advise(high=LAND, overlapping=(SITE,))

    assert result.key == "consult_first"
    assert result.text == "계획을 확정하기 전에 관할 기관과 먼저 협의하는 것이 좋겠습니다."
    assert result.notes == ["구역이 지정구역 또는 보호구역과 겹칩니다: 시험용 유산 T1(사적)."]


@pytest.mark.parametrize(
    ("high", "key"),
    [
        # 24.94%는 표에 "24.9%"로 보인다
        (2_494.0, "no_strong_signal"),
        # 24.99%, 24.9997%는 표에 "25.0%"로 보이므로 기준에 해당한다
        (2_499.0, "onsite_review_first"),
        (2_499.97, "onsite_review_first"),
        (2_500.0, "onsite_review_first"),
        (2_500.1, "onsite_review_first"),
        (LAND, "onsite_review_first"),
    ],
)
def test_a_quarter_of_high_area_asks_for_an_onsite_review_first(high: float, key: str) -> None:
    assert advise(high=high).key == key


@pytest.mark.parametrize(
    ("middle", "key"),
    [
        # '보통' 39.94% + '높음' 10% → 표에 39.9 + 10.0 = 49.9%
        (4_994.0, "no_strong_signal"),
        # 39.99% + 10% → 표에 40.0 + 10.0 = 50.0%
        (4_999.0, "onsite_review_with_layout"),
        (5_000.0, "onsite_review_with_layout"),
        (LAND, "onsite_review_with_layout"),
    ],
)
def test_half_of_at_least_middle_area_asks_for_a_review_with_the_layout(
    middle: float, key: str
) -> None:
    assert advise(high=1_000.0, middle=middle).key == key


def test_the_decision_never_contradicts_the_percentage_that_is_shown() -> None:
    below = advise(high=99.7, land=400.0)  # 24.925%, 표에 24.9%
    reached = advise(high=99.99, land=400.0)  # 24.9975%, 표에 25.0%

    assert below.key == "no_strong_signal"
    assert "24.9%" in below.notes[0]
    assert reached.key == "onsite_review_first"
    assert "25.0%" in reached.notes[0]


def test_the_high_line_wins_over_the_middle_line() -> None:
    assert advise(high=3_000.0, middle=9_000.0).key == "onsite_review_first"


def test_the_boundary_tolerates_the_noise_of_area_sums() -> None:
    assert advise(high=2_499.999999).key == "onsite_review_first"
    assert advise(high=1_000.0, middle=4_999.999999).key == "onsite_review_with_layout"


def test_the_notes_state_the_share_and_that_the_criteria_are_not_measured() -> None:
    first = advise(high=3_333.3)
    layout = advise(high=1_000.0, middle=6_000.0)
    none = advise(high=2_494.0, middle=4_994.0)

    assert first.notes[0].startswith("'높음' 이상 구간이 분석한 구역의 33.3%로")
    assert layout.notes[0].startswith("'보통' 이상 구간이 분석한 구역의 60.0%로")
    # 표에는 24.9 / 25.0 / 50.1이 보이므로 문장도 24.9%와 49.9%다
    assert "24.9%" in none.notes[0]
    assert "49.9%" in none.notes[0]
    for result in (first, layout, none):
        assert "25%와 50%는 측정값이 아니라 공개된 판단 기준입니다." in result.notes[0]


@pytest.mark.parametrize(
    ("weak", "added"), [(5_000.0, False), (5_000.000001, False), (5_001.0, True)]
)
def test_the_weak_data_sentence_needs_more_than_half_of_the_area(weak: float, added: bool) -> None:
    result = advise(weak=weak)

    assert len(result.notes) == (2 if added else 1)
    if added:
        assert "자료가 부족해 현장 확인이 더 중요합니다" in result.notes[1]
        assert "신뢰도가 '낮음' 이하이거나 불확실성이 '높음' 이상인 면적이" in result.notes[1]
        assert "50.0%" in result.notes[1]


@pytest.mark.parametrize(("rows", "added"), [(499, False), (500, False), (501, True)])
def test_the_weak_data_sentence_follows_the_table_when_it_shows_the_number(
    rows: int, added: bool
) -> None:
    result = recommend(
        overlapping=(),
        risk_classes=table(LAND, 0.0, 0.0, 0.0, 0.0),
        analyzed_m2=LAND,
        weak_m2=5_004.0,  # 면적만 보면 절반을 넘지만 표의 값으로 판정한다
        weak_rows=rows,
        classes=CLASSES,
    )

    assert len(result.notes) == (2 if added else 1)
    if added:
        assert "분석한 구역의 50.1%입니다" in result.notes[1]


@pytest.mark.parametrize(
    ("weak", "low_confidence", "high_uncertainty", "expected"),
    [
        # 신뢰도 조건이 다른 조건을 품음 → 신뢰도표의 1·2등급
        (6_000.0, 6_000.0, 2_000.0, 600),
        # 불확실성 조건이 다른 조건을 품음 → 불확실성표의 4·5등급
        (7_000.0, 1_000.0, 7_000.0, 700),
        # 둘 다 같은 면적이면 문장에서 먼저 말하는 신뢰도표
        (5_000.0, 5_000.0, 5_000.0, 500),
        # 일부만 겹치면 어느 표에도 없다
        (8_000.0, 6_000.0, 4_000.0, None),
    ],
)
def test_weak_data_has_a_table_number_only_when_one_condition_contains_the_other(
    weak: float, low_confidence: float, high_uncertainty: float, expected: int | None
) -> None:
    def low_rows(area: float) -> Sequence[ClassArea]:
        return table(area / 2, area / 2, LAND - area, 0.0, 0.0)

    def high_rows(area: float) -> Sequence[ClassArea]:
        return table(0.0, 0.0, LAND - area, area / 2, area / 2)

    shown = weak_rows_tenths(
        weak_m2=weak,
        low_confidence_m2=low_confidence,
        high_uncertainty_m2=high_uncertainty,
        confidence=low_rows(low_confidence),
        uncertainty=high_rows(high_uncertainty),
    )

    assert shown == expected  # 0.1% 단위


@pytest.mark.parametrize(
    "arguments",
    [{"overlapping": (SITE,)}, {"high": LAND}, {"middle": LAND}, {}],
)
def test_the_weak_data_sentence_can_follow_any_of_the_four_lines(
    arguments: dict[str, Any],
) -> None:
    result = advise(weak=LAND, **arguments)

    assert len(result.notes) == 2
    assert "100.0%" in result.notes[1]


@pytest.mark.parametrize(
    "arguments",
    [{"overlapping": (SITE,)}, {"high": LAND}, {"middle": LAND}, {}],
)
def test_no_recommendation_makes_an_assertion(arguments: dict[str, Any]) -> None:
    result = advise(weak=LAND, **arguments)

    for sentence in (result.text, *result.notes):
        assert_no_assertions(sentence)


def test_the_no_signal_line_does_not_claim_there_is_no_heritage() -> None:
    assert "유산이 없다는 뜻은 아닙니다" in advise().text

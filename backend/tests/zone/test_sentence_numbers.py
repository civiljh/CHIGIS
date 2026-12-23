"""문장에 적힌 비율·면적과 응답의 숫자 항목이 같은지 확인한다 (ADR-0006).

화면과 보고서는 서버가 준 문장과 숫자를 그대로 나란히 보여 준다. 기댓값은 응답의 숫자 항목에서
계산한다. 면적을 정확히 정해야 해서 EPSG:5179 도형으로 분석하며, 자료는 모두 지어냈다.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence
from typing import Any, Final

import numpy as np
import pytest
import shapely
from shapely.affinity import rotate
from shapely.geometry import Polygon, box

from chigis.display import display_measure
from chigis.errors import AppError
from chigis.zone.context import ZoneContext
from chigis.zone.models import ClassArea, InsideSummary, SurroundingsSummary, ZoneAnalysis
from tests.zone.support import (
    BASE_E,
    BASE_N,
    analyze_polygon,
    cell,
    flat_grid,
    make_context,
    site,
    water,
)

E, N = BASE_E, BASE_N
# 위험도 등급(1–5)마다 그 등급이 되는 점수. 경계는 35·65·85·95다.
SCORE_OF_LEVEL: Final = {1: 10.0, 2: 50.0, 3: 70.0, 4: 90.0, 5: 96.0}


def tenths(value: float) -> int:
    """응답의 값(소수 첫째 자리까지)을 0.1 단위의 정수로."""
    assert round(value, 1) == value, value
    return round(value * 10)


def shares(classes: Sequence[ClassArea]) -> list[float]:
    return [item.percent for item in classes]


def shown_at_least(classes: Sequence[ClassArea], level: int) -> int:
    """등급표에서 `level` 이상인 줄을 더한 값(0.1% 단위)."""
    return sum(tenths(item.percent) for item in classes if item.level >= level)


def class_tables(part: InsideSummary | SurroundingsSummary) -> list[list[ClassArea]]:
    """위험도, 환경 유사도, 신뢰도, 불확실성, 유형별 등급표."""
    assert part.risk is not None
    assert part.environment is not None
    assert part.confidence is not None
    assert part.uncertainty is not None
    assert part.types is not None
    return [
        part.risk.classes,
        part.environment.classes,
        part.confidence.classes,
        part.uncertainty.classes,
        *(item.classes for item in part.types),
    ]


def assert_tables_add_up(part: InsideSummary | SurroundingsSummary) -> None:
    for classes in class_tables(part):
        assert sum(tenths(value) for value in shares(classes)) == 1000, shares(classes)


def strip(*widths: tuple[float, dict[str, float]]) -> tuple[ZoneContext, Polygon]:
    """동쪽으로 늘어선 격자마다 정해진 높이(m)만큼을 덮는 다각형.

    격자 폭이 모두 100m라서, 높이의 합이 100이면 높이가 곧 그 격자의 면적 비율(%)이다.
    `widths`는 (높이, 격자 값) 순서다.
    """
    cells = [cell(col, 0, **values) for col, (_, values) in enumerate(widths)]
    parts = [box(E + 100 * col, N, E + 100 * (col + 1), N + h) for col, (h, _) in enumerate(widths)]
    polygon = shapely.union_all(parts)
    assert isinstance(polygon, Polygon)
    return make_context(cells), polygon


def by_level(*levels: tuple[int, float]) -> tuple[ZoneContext, Polygon]:
    """(위험도 등급, 면적 비율 %)마다 격자 한 칸."""
    return strip(*((share, {"risk_score": SCORE_OF_LEVEL[level]}) for level, share in levels))


def note(result: ZoneAnalysis) -> str:
    return result.recommendation.notes[0]


# --- 1. 등급표의 비율은 합이 정확히 100.0 -----------------------------------------------------


def test_every_class_table_adds_up_to_exactly_one_hundred_percent() -> None:
    cells = [
        cell(
            col,
            row,
            risk_score=11 * col + 19 * row,
            environment_score=19 * col + 7 * row,
            score_tomb=29 * col + 3 * row,
            data_confidence=13 * col + 19 * row,
            prediction_uncertainty=5 * col + 9 * row,
        )
        for row in range(4)
        for col in range(4)
    ]
    triangle = Polygon([(E + 13, N + 7), (E + 371, N + 43), (E + 129, N + 349)])

    result = analyze_polygon(make_context(cells), triangle)

    assert_tables_add_up(result.inside)
    assert_tables_add_up(result.surroundings)


def test_a_third_each_gets_the_missing_tenth_from_the_front() -> None:
    context, polygon = by_level((1, 33.0), (2, 33.0), (3, 33.0))

    result = analyze_polygon(context, polygon)

    assert shares(result.inside.risk.classes) == [33.4, 33.3, 33.3, 0.0, 0.0]


# --- 2. '높음' 이상, '보통' 이상은 표에 보이는 값의 합 ----------------------------------------


def test_the_forty_one_percent_example_reads_the_same_in_the_sentence_and_the_table() -> None:
    # 65,126.4 / 157,782.6 = 41.276%. 전에는 문장이 41.2%, 표가 41.3%였다.
    total = 157_782.6
    context, polygon = by_level(
        (2, 9_742.5 / total * 100), (3, 82_913.7 / total * 100), (4, 65_126.4 / total * 100)
    )

    result = analyze_polygon(context, polygon)

    assert shares(result.inside.risk.classes) == [0.0, 6.2, 52.5, 41.3, 0.0]
    assert note(result).startswith("'높음' 이상 구간이 분석한 구역의 41.3%로")


def test_a_high_and_very_high_split_uses_the_sum_of_the_two_rows() -> None:
    # 정확한 '높음' 이상은 41.276%지만 표의 두 줄을 더하면 30.6 + 10.6 = 41.2%다.
    context, polygon = by_level((2, 6.174), (3, 52.550), (4, 30.638), (5, 10.638))

    result = analyze_polygon(context, polygon)

    assert shares(result.inside.risk.classes) == [0.0, 6.2, 52.6, 30.6, 10.6]
    assert note(result).startswith("'높음' 이상 구간이 분석한 구역의 41.2%로")


@pytest.mark.parametrize(
    ("exact", "shown", "key"),
    [
        (24.94, 249, "no_strong_signal"),
        (24.96, 250, "onsite_review_first"),
        (25.00, 250, "onsite_review_first"),
    ],
)
def test_the_quarter_criterion_is_judged_with_the_table_sum(
    exact: float, shown: int, key: str
) -> None:
    context, polygon = by_level((1, 100 - exact), (4, exact))

    result = analyze_polygon(context, polygon)

    assert shown_at_least(result.inside.risk.classes, 4) == shown
    assert result.recommendation.key == key
    if key == "onsite_review_first":
        assert note(result).startswith(f"'높음' 이상 구간이 분석한 구역의 {shown / 10:.1f}%로")
    else:
        assert f"'높음' 이상 구간은 {shown / 10:.1f}%" in note(result)


def test_an_exact_quarter_that_the_table_shows_as_less_does_not_reach_the_criterion() -> None:
    # 정확히 25%지만 모자란 0.1%가 아래 세 등급으로 가서 표의 '높음' 이상은 12.4 + 12.5 = 24.9%다.
    context, polygon = by_level((1, 29.97), (2, 29.97), (3, 15.06), (4, 12.45), (5, 12.55))

    result = analyze_polygon(context, polygon)

    assert shown_at_least(result.inside.risk.classes, 4) == 249
    assert result.recommendation.key == "no_strong_signal"
    assert "'높음' 이상 구간은 24.9%" in note(result)


@pytest.mark.parametrize(
    ("exact", "shown", "key"),
    [(49.94, 499, "no_strong_signal"), (49.96, 500, "onsite_review_with_layout")],
)
def test_the_half_criterion_is_judged_with_the_table_sum(
    exact: float, shown: int, key: str
) -> None:
    context, polygon = by_level((1, 100 - exact), (3, exact))

    result = analyze_polygon(context, polygon)

    assert shown_at_least(result.inside.risk.classes, 3) == shown
    assert result.recommendation.key == key
    assert "'보통' 이상 구간" in note(result)
    assert f"{shown / 10:.1f}%" in note(result)


# --- 3. 자료 부족 문장: 표의 줄과 같은 면적이면 표의 합을 쓴다 --------------------------------

LOW: Final = {"data_confidence": 30.0}  # 신뢰도 2등급('낮음')
UNSURE: Final = {"prediction_uncertainty": 25.0}  # 불확실성 4등급('높음')


def weak_note(*parts: tuple[float, dict[str, float]]) -> tuple[ZoneAnalysis, str | None]:
    context, polygon = strip(*parts)
    result = analyze_polygon(context, polygon)
    notes = result.recommendation.notes
    return result, notes[1] if len(notes) > 1 else None


def test_weak_data_equal_to_the_low_confidence_rows_is_said_with_those_rows() -> None:
    # 불확실성이 높은 곳이 모두 신뢰도가 낮은 곳 안에 있다. 정확한 비율 62.56%.
    result, sentence = weak_note((12.56, LOW | UNSURE), (50.0, LOW), (37.44, {}))

    assert shares(result.inside.confidence.classes)[:2] == [0.0, 62.6]
    assert sentence is not None
    assert "분석한 구역의 62.6%입니다" in sentence


def test_weak_data_equal_to_the_high_uncertainty_rows_is_said_with_those_rows() -> None:
    result, sentence = weak_note((12.56, LOW | UNSURE), (50.0, UNSURE), (37.44, {}))

    assert shares(result.inside.uncertainty.classes)[3:] == [62.6, 0.0]
    assert sentence is not None
    assert "분석한 구역의 62.6%입니다" in sentence


def test_weak_data_that_no_table_shows_keeps_the_truncated_share() -> None:
    # 두 조건이 겹치지 않아 합집합(62.56%)과 같은 값이 어느 표에도 없다.
    _, sentence = weak_note((31.28, LOW), (31.28, UNSURE), (37.44, {}))

    assert sentence is not None
    assert "분석한 구역의 62.5%입니다" in sentence


@pytest.mark.parametrize(("exact", "added"), [(49.96, False), (50.04, False), (50.06, True)])
def test_more_than_half_is_judged_with_the_table_when_the_table_shows_it(
    exact: float, added: bool
) -> None:
    result, sentence = weak_note((exact, LOW), (100 - exact, {}))

    assert (shares(result.inside.confidence.classes)[1] > 50) is added
    assert (sentence is not None) is added


# --- 5. 문장 속 면적은 응답 값의 버림 ---------------------------------------------------------


def areas_in(text: str) -> list[int]:
    """문장에 적힌 면적. "1만㎡", "3만㎡" 같은 기준값은 숫자 바로 뒤가 ㎡가 아니라서 빠진다."""
    return [int(found.replace(",", "")) for found in re.findall(r"(\d[\d,]*)㎡", text)]


def warning(result: ZoneAnalysis, code: str) -> str:
    return next(item.message for item in result.warnings if item.code == code)


def check_of(result: ZoneAnalysis, key: str) -> Any:
    return next(item for item in result.checks if item.key == key)


FRACTIONS: Final = (0.94, 0.95, 0.96, 0.99)


@pytest.mark.parametrize("fraction", FRACTIONS)
def test_the_zone_area_in_the_sentence_is_the_shown_value_truncated(fraction: float) -> None:
    result = analyze_polygon(
        make_context(flat_grid(1, 2)), box(E, N, E + 10, N + (1000 + fraction) / 10)
    )

    assert areas_in(check_of(result, "area_threshold").detail) == [math.floor(result.zone.area_m2)]


@pytest.mark.parametrize("fraction", FRACTIONS)
def test_the_water_area_in_the_sentence_is_the_shown_value_truncated(fraction: float) -> None:
    context = make_context([cell(0, 0)], excluded=[water(1, 0)])

    result = analyze_polygon(context, box(E + 90, N, E + 100 + (224 + fraction) / 10, N + 10))

    assert areas_in(warning(result, "zone_partly_water")) == [
        math.floor(result.zone.excluded_area_m2)
    ]


@pytest.mark.parametrize("fraction", FRACTIONS)
def test_the_outside_area_in_the_sentence_is_the_shown_value_truncated(fraction: float) -> None:
    context = make_context([cell(0, 0)])

    result = analyze_polygon(context, box(E + 90, N, E + 100 + (224 + fraction) / 10, N + 10))

    assert areas_in(warning(result, "zone_partly_outside")) == [
        math.floor(result.zone.outside_area_m2)
    ]


@pytest.mark.parametrize("fraction", FRACTIONS)
def test_the_land_area_in_the_excavation_sentence_is_the_shown_value_truncated(
    fraction: float,
) -> None:
    result = analyze_polygon(
        make_context(flat_grid(1, 2)),
        box(E, N, E + 10, N + (1000 + fraction) / 10),
        building_area_m2=5_000,
    )

    requested, land = areas_in(warning(result, "excavation_exceeds_zone"))
    assert land == math.floor(result.zone.analyzed_area_m2)
    assert requested == 5_000


@pytest.mark.parametrize("fraction", FRACTIONS)
@pytest.mark.parametrize("above", [0.051, 0.06, 0.2, 1.0])
def test_the_requested_excavation_in_the_sentence_is_larger_than_the_land(
    fraction: float, above: float
) -> None:
    # 입력값이 화면의 육지보다 0.05㎡만 넘게 넓어도 문장의 두 수가 같아지면 안 된다.
    zone = box(E, N, E + 10, N + (224 + fraction) / 10)
    result = analyze_polygon(
        make_context([cell(0, 0)]),
        zone,
        building_area_m2=display_measure(zone.area) + above,
    )

    requested, shown_land = areas_in(warning(result, "excavation_exceeds_zone"))
    assert shown_land == math.floor(result.zone.analyzed_area_m2)
    assert requested > shown_land


@pytest.mark.parametrize(
    ("area", "status", "words"),
    [(29_999.94, "not_indicated", "3만㎡보다 좁"), (29_999.96, "may_apply", "3만㎡ 이상")],
)
def test_the_area_threshold_is_judged_with_the_shown_area(
    area: float, status: str, words: str
) -> None:
    result = analyze_polygon(make_context(flat_grid(1, 3)), box(E, N, E + 100, N + area / 100))

    check = check_of(result, "area_threshold")
    assert check.status == status
    assert words in check.detail
    assert areas_in(check.detail) == [math.floor(result.zone.area_m2)]


# --- 6. 시 경계 밖 비율 -----------------------------------------------------------------------


def screen_share(result: ZoneAnalysis) -> int:
    """화면이 적는 "분석한 비율"(0.1% 단위). 버리며 999를 넘기지 않는다."""
    zone = result.zone
    return min(999, tenths(zone.analyzed_area_m2) * 1000 // tenths(zone.area_m2))


def outside_text(result: ZoneAnalysis) -> str:
    found = re.search(r"㎡\(([^)]+)\)", warning(result, "zone_partly_outside"))
    assert found
    return found.group(1)


@pytest.mark.parametrize(
    ("outside_percent", "sentence", "analysed_on_screen"),
    [
        (0.03, "0.1%", 999),
        (78.03, "78.1%", 219),
        (78.1, "78.1%", 219),
        (99.97, "99.9% 초과", 0),
    ],
)
def test_the_share_outside_the_city_complements_the_analysed_share_on_screen(
    outside_percent: float, sentence: str, analysed_on_screen: int
) -> None:
    # 10,000㎡ 구역 가운데 동쪽 `outside_percent`%가 격자 밖이다.
    inside_width = 100 - outside_percent
    zone = box(E + 100 - inside_width, N, E + 200 - inside_width, N + 100)

    result = analyze_polygon(make_context([cell(0, 0)]), zone)

    assert outside_text(result) == sentence
    assert screen_share(result) == analysed_on_screen
    assert result.zone.excluded_area_m2 == 0.0


def test_without_water_the_two_shares_of_a_random_zone_make_one_hundred_percent() -> None:
    context = make_context(flat_grid(10, 10))
    rng = np.random.default_rng(20261222)
    checked = 0
    for _ in range(200):
        west, south = rng.uniform(-400, 990, size=2)
        width, height = rng.uniform(15, 500, size=2)
        zone = box(E + west, N + south, E + west + width, N + south + height)
        try:
            result = analyze_polygon(context, zone)
        except AppError:
            continue
        if all(item.code != "zone_partly_outside" for item in result.warnings):
            continue
        checked += 1
        sentence = outside_text(result)
        if sentence == "99.9% 초과":
            assert screen_share(result) == 0, result.zone
        else:
            outside = tenths(float(sentence.removesuffix("%")))
            assert screen_share(result) + outside == 1000, result.zone
    assert checked >= 30


# --- 겹치는 유산 수와 개발 영향의 면적 ---------------------------------------------------------


def test_a_heritage_with_a_designated_and_a_protection_area_counts_once() -> None:
    heritage = [
        site("A", box(E + 10, N + 10, E + 40, N + 40)),
        site("A", box(E + 40, N + 10, E + 60, N + 40), zone_kind="protection"),
    ]
    context = make_context(flat_grid(1, 1), heritage=heritage)

    result = analyze_polygon(context, box(E, N, E + 100, N + 100))

    listed = [(item.code, item.zone) for item in result.heritage.overlaps]
    assert listed == [("A", "designated"), ("A", "protection")]
    detail = check_of(result, "designated_overlap").detail
    assert detail.startswith("구역이 유산 1건의 지정구역 또는 보호구역과 겹칩니다: 시험용 유산 A(")


def test_the_development_impact_uses_the_areas_shown_in_the_table() -> None:
    # 등급 면적 100.06 / 100.04 / 100.04㎡. 표는 합 300.1에 맞춰 100.1 / 100.0 / 100.0이다.
    context, polygon = by_level((1, 1.0006), (4, 1.0004), (5, 1.0004))

    result = analyze_polygon(context, polygon)

    table = [item.area_m2 for item in result.inside.risk.classes]
    assert table == [100.1, 0.0, 0.0, 100.0, 100.0]
    assert result.impact.high_risk_area_m2 == 200.0  # 반올림하기 전의 합은 200.08
    assert result.impact.excavation_area_m2 == 300.1
    assert result.impact.excavation_in_high_risk_m2.model_dump() == {"min": 200.0, "max": 200.0}


def test_high_area_that_the_table_shows_as_zero_counts_as_none() -> None:
    # '높음' 0.053㎡는 면적 잡음(0.05㎡)보다 크지만 표에서는 0.0이다.
    context, polygon = by_level((1, 1.0009), (4, 0.00053))

    result = analyze_polygon(context, polygon)

    table = [item.area_m2 for item in result.inside.risk.classes]
    assert table == [100.1, 0.0, 0.0, 0.0, 0.0]
    assert result.impact.high_risk_area_m2 == 0.0
    assert result.impact.excavation_in_high_risk_m2.model_dump() == {"min": 0.0, "max": 0.0}
    assert result.impact.avoidable_by_layout is None


@pytest.mark.parametrize(("requested", "warned"), [(100.12, False), (100.2, True)])
def test_the_excavation_is_compared_with_the_shown_land(requested: float, warned: bool) -> None:
    # 분석한 육지 100.06㎡는 화면에 100.1㎡로 보인다. 이보다 0.05㎡ 넘게 넓어야 줄였다고 알린다.
    context, polygon = by_level((1, 1.0006))

    result = analyze_polygon(context, polygon, building_area_m2=requested)

    assert result.impact.excavation_area_m2 == result.inside.area_m2 == 100.1
    messages = [w.message for w in result.warnings if w.code == "excavation_exceeds_zone"]
    assert [areas_in(message) for message in messages] == ([[101, 100]] if warned else [])


# --- 무작위 구역 300개 ------------------------------------------------------------------------


def random_context(rng: np.random.Generator) -> ZoneContext:
    """30×30 격자. 값이 서쪽에서 동쪽으로, 남쪽에서 북쪽으로 덩어리지게 달라진다.

    덩어리가 있어야 구역마다 비율이 크게 달라져 25%·50% 기준의 양쪽이 모두 나온다. 북동쪽
    가장자리의 몇 칸은 수면이다.
    """
    cells, excluded = [], []
    for row in range(30):
        for col in range(30):
            if col >= 24 and row >= 22:
                excluded.append(water(col, row))
                continue
            risk = min(100.0, max(0.0, (col // 5) * 20 - 5 + rng.uniform(-25, 15)))
            cells.append(
                cell(
                    col,
                    row,
                    risk_score=risk,
                    environment_score=rng.uniform(0, 100),
                    score_tomb=rng.uniform(0, 100),
                    data_confidence=float(rng.choice([30.0, 70.0] if row < 15 else [50.0, 90.0])),
                    prediction_uncertainty=float(
                        rng.choice([8.0, 25.0] if col // 4 % 2 else [4.0, 8.0])
                    ),
                )
            )
    return make_context(cells, excluded=excluded)


def random_zone(rng: np.random.Generator) -> Polygon:
    size = rng.choice([rng.uniform(15, 150), rng.uniform(170, 180), rng.uniform(150, 1200)])
    cx, cy = E + rng.uniform(-100, 3100), N + rng.uniform(-100, 3100)
    if rng.random() < 0.5:
        height = size * rng.uniform(0.6, 1.4)
        rectangle = box(cx - size / 2, cy - height / 2, cx + size / 2, cy + height / 2)
        turned = rotate(rectangle, rng.uniform(0, 180), origin="center")
        assert isinstance(turned, Polygon)
        return turned
    count = int(rng.integers(3, 13))
    points = []
    for index in range(count):
        angle = 2 * math.pi * index / count
        radius = size / 2 * rng.uniform(0.4, 1.2)
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return Polygon(points)


def check_risk_sentence(result: ZoneAnalysis, seen: Counter[str]) -> None:
    classes = result.inside.risk.classes
    high, middle = shown_at_least(classes, 4), shown_at_least(classes, 3)
    stated = {
        label: tenths(float(value))
        for label, value in re.findall(
            r"'(높음|보통)' 이상 구간(?:이 분석한 구역의|은) ([\d.]+)%", note(result)
        )
    }
    if high >= 250:
        assert (result.recommendation.key, stated) == ("onsite_review_first", {"높음": high})
    elif middle >= 500:
        key = result.recommendation.key
        assert (key, stated) == ("onsite_review_with_layout", {"보통": middle})
    else:
        assert result.recommendation.key == "no_strong_signal"
        assert stated == {"높음": high, "보통": middle}
    seen[result.recommendation.key] += 1


def check_weak_sentence(
    context: ZoneContext, polygon: Polygon, result: ZoneAnalysis, seen: Counter[str]
) -> None:
    cells = context.cells
    overlap = cells.index.overlaps(polygon)
    low = cells.confidence_level[overlap.indices] <= 2
    unsure = cells.uncertainty_level[overlap.indices] >= 4
    exact = float(overlap.areas[low | unsure].sum()) / overlap.total_m2 * 100
    if not (unsure & ~low).any():
        kind = "신뢰도표"
        shown = sum(tenths(p) for p in shares(result.inside.confidence.classes)[:2])
    elif not (low & ~unsure).any():
        kind = "불확실성표"
        shown = sum(tenths(p) for p in shares(result.inside.uncertainty.classes)[3:])
    else:
        kind = "표에 없음"
        shown = math.floor(round(exact, 5) * 10)
    added = len(result.recommendation.notes) == 2
    assert added is (round(exact, 5) > 50 if kind == "표에 없음" else shown > 500), (kind, exact)
    if added:
        assert f"분석한 구역의 {shown / 10:.1f}%입니다" in result.recommendation.notes[1], kind
        seen[f"자료 부족({kind})"] += 1


def check_area_sentences(result: ZoneAnalysis, seen: Counter[str]) -> None:
    zone = result.zone
    threshold = check_of(result, "area_threshold")
    assert areas_in(threshold.detail) == [math.floor(zone.area_m2)]
    assert (threshold.status == "may_apply") is (zone.area_m2 >= 30_000)
    seen[threshold.status] += 1
    for item in result.warnings:
        if item.code == "zone_partly_water":
            assert areas_in(item.message) == [math.floor(zone.excluded_area_m2)]
        elif item.code == "zone_partly_outside":
            assert areas_in(item.message) == [math.floor(zone.outside_area_m2)]
            share = 1000 - (
                tenths(zone.analyzed_area_m2) + tenths(zone.excluded_area_m2)
            ) * 1000 // tenths(zone.area_m2)
            assert outside_text(result) == ("99.9% 초과" if share == 1000 else f"{share / 10:.1f}%")
        elif item.code == "excavation_exceeds_zone":
            requested, land = areas_in(item.message)
            conditions = result.impact.conditions
            assert requested == math.ceil(
                (conditions.building_area_m2 or 0) + (conditions.infrastructure_area_m2 or 0)
            )
            assert land == math.floor(zone.analyzed_area_m2)
            assert requested > land
        else:
            continue
        seen[item.code] += 1


def check_impact(result: ZoneAnalysis, requested: float | None, seen: Counter[str]) -> None:
    """개발 영향의 면적을 화면에 보이는 값으로 다시 계산한다(0.1㎡ 단위의 정수)."""
    impact = result.impact
    rows = result.inside.risk.classes
    land = tenths(result.inside.area_m2)
    high = tenths(rows[3].area_m2) + tenths(rows[4].area_m2)
    excavation = tenths(impact.excavation_area_m2)
    least = tenths(impact.excavation_in_high_risk_m2.min)
    assert tenths(impact.high_risk_area_m2) == high
    assert excavation == (
        land if requested is None else min(tenths(display_measure(requested)), land)
    )
    assert tenths(impact.excavation_in_high_risk_m2.max) == min(excavation, high)
    # 입력의 소수 둘째 자리가 5이면(반올림의 경계) 0.1㎡까지 다를 수 있다. 입력에서 면적을 뺀 값이
    # 실수 오차로 100.15 → 0.04999…처럼 경계 아래로 내려가, 입력을 반올림한 값에서 뺀 것과 갈린다.
    on_boundary = requested is not None and round(requested * 100) % 10 == 5
    assert abs(least - max(0, excavation - (land - high))) <= (1 if on_boundary else 0)
    assert impact.avoidable_by_layout == (None if high == 0 else least == 0)
    seen[f"avoidable {impact.avoidable_by_layout}"] += 1


def test_every_number_in_the_sentences_of_three_hundred_random_zones_matches() -> None:
    rng = np.random.default_rng(20261222)
    context = random_context(rng)
    seen: Counter[str] = Counter()
    while seen["analysed"] < 300:
        polygon = random_zone(rng)
        conditions: dict[str, float] = {}
        if rng.random() < 0.5:
            decimals = int(rng.integers(0, 3))
            conditions["building_area_m2"] = round(polygon.area * rng.uniform(0.5, 1.5), decimals)
        try:
            result = analyze_polygon(context, polygon, **conditions)
        except AppError:
            continue
        seen["analysed"] += 1
        assert_tables_add_up(result.inside)
        if result.surroundings.risk is not None:
            assert_tables_add_up(result.surroundings)
        check_risk_sentence(result, seen)
        check_weak_sentence(context, polygon, result, seen)
        check_area_sentences(result, seen)
        check_impact(result, conditions.get("building_area_m2"), seen)

    # 모든 갈래가 실제로 시험됐는지 확인한다.
    expected = [
        "onsite_review_first",
        "onsite_review_with_layout",
        "no_strong_signal",
        "자료 부족(신뢰도표)",
        "자료 부족(불확실성표)",
        "자료 부족(표에 없음)",
        "may_apply",
        "not_indicated",
        "zone_partly_water",
        "zone_partly_outside",
        "excavation_exceeds_zone",
        "avoidable None",
        "avoidable True",
        "avoidable False",
    ]
    assert not [name for name in expected if seen[name] == 0], dict(seen)

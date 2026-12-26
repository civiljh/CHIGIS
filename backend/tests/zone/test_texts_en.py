"""구역 분석의 영어 문장 (`zone.texts_en`): 한국어와 같은 수, 남은 한글 없음, 모든 경우 (ADR-0014).

인공 격자와 유산만 쓴다. 이름은 시험용 낱말표로 옮긴다.
"""

import inspect
from collections.abc import Callable, Iterator, Sequence
from functools import wraps
from typing import Any, Final, get_args

import pytest
from shapely.geometry import Polygon, box

from chigis.i18n.rules import apply_rules, rules_for
from chigis.zone import texts, texts_en
from chigis.zone.context import ZoneContext
from chigis.zone.models import DevelopmentType, RecommendationKey, WarningCode, ZoneAnalysis
from tests.i18n.support import (
    SYNTHETIC_WORLD_PHRASES,
    assert_english,
    assert_same_numbers,
    untranslated,
    use_synthetic_english,
)
from tests.zone.support import (
    BASE_E,
    BASE_N,
    analyze_polygon,
    analyze_polygon_in,
    cell,
    make_context,
    site,
    water,
)

E, N = BASE_E, BASE_N
# `texts`와 `texts_en`의 함수
FUNCTIONS: Final = sorted(
    name
    for name, value in vars(texts.ZoneTexts).items()
    if inspect.isfunction(value) and not name.startswith("_")
)


@pytest.fixture(autouse=True)
def _synthetic(monkeypatch: pytest.MonkeyPatch) -> None:
    use_synthetic_english(monkeypatch, list(SYNTHETIC_WORLD_PHRASES))


def _both(name: str, *args: Any, **kwargs: Any) -> str:
    korean = getattr(texts, name)(*args, **kwargs)
    english = getattr(texts_en, name)(*args, **kwargs)
    return assert_english(korean, english)


def test_every_function_of_the_protocol_is_listed() -> None:
    sentences = {
        name
        for name, value in vars(texts).items()
        if inspect.isfunction(value)
        and value.__module__ == texts.__name__
        and not name.startswith("_")
    }
    # `whole_area`와 `share_percent`는 두 문구 모듈이 함께 쓰는 수 적기다.
    assert set(FUNCTIONS) == sentences - {"whole_area", "share_percent"}
    for name in FUNCTIONS:
        korean = inspect.signature(getattr(texts, name))
        english = inspect.signature(getattr(texts_en, name))
        assert list(korean.parameters) == list(english.parameters), name


def test_the_constants_have_the_same_keys_and_links() -> None:
    for name in ("CHECK_TITLES", "TYPE_NAMES", "RECOMMENDATION_TEXTS"):
        korean, english = getattr(texts, name), getattr(texts_en, name)
        assert list(korean) == list(english)
        for key, text in korean.items():
            assert_english(text, english[key])
    for name in ("PERMIT_CULTURAL", "PERMIT_REGISTERED", "PERMIT_MIXED"):
        assert_english(getattr(texts, name), getattr(texts_en, name))
    assert_english(texts.FAR_FROM_KNOWN_SITES_MESSAGE, texts_en.FAR_FROM_KNOWN_SITES_MESSAGE)
    assert [(key, unit) for key, _, unit in texts.TERRAIN_LABELS] == [
        (key, unit) for key, _, unit in texts_en.TERRAIN_LABELS
    ]
    for (_, korean_label, _), (_, english_label, _) in zip(
        texts.TERRAIN_LABELS, texts_en.TERRAIN_LABELS, strict=True
    ):
        assert_english(korean_label, english_label)


def _laws(module: texts.ZoneTexts) -> list[tuple[str, str]]:
    laws = [
        *module.LAW_AREA_THRESHOLD,
        *module.LAW_DESIGNATED_OVERLAP.values(),
        *module.LAW_PRESERVATION.values(),
        module.LAW_PRESERVATION_DIAGNOSIS,
        *module.LAW_BURIED_HERITAGE,
    ]
    return [(law.title, law.url) for law in laws]


def test_law_titles_are_english_and_link_to_the_same_pages() -> None:
    for (korean, korean_url), (english, english_url) in zip(
        _laws(texts), _laws(texts_en), strict=True
    ):
        assert english_url == korean_url
        assert_english(korean, english)


@pytest.mark.parametrize("may_apply", [True, False])
@pytest.mark.parametrize("area", [29_999.9, 30_000.0, 1_234_567.8])
def test_area_threshold(area: float, may_apply: bool) -> None:
    _both("area_threshold_detail", area, may_apply=may_apply)


@pytest.mark.parametrize("count", [1, 2, 7])
def test_counted_heritage_sentences(count: int) -> None:
    items = [(f"시험용 유산 S{n}", "사적") for n in range(1, count + 1)]
    korean_listing = texts.format_heritage_list(items)
    listing = assert_english(korean_listing, texts_en.format_heritage_list(items))
    assert ("and 2 more" in listing) is (count > 5)

    unknown = ["시험용 종목", "시험용 종목"]
    korean = texts.designated_overlap_detail(
        count=count,
        listing=korean_listing,
        permit=texts.PERMIT_MIXED,
        unknown_designations=unknown,
    )
    english = assert_english(
        korean,
        texts_en.designated_overlap_detail(
            count=count,
            listing=listing,
            permit=texts_en.PERMIT_MIXED,
            unknown_designations=unknown,
        ),
    )
    assert f"{count} heritage {'site' if count == 1 else 'sites'}:" in english
    assert english.count("Test designation") == 1

    for registered in (0, 1, 2):
        korean = texts.preservation_detail_applies(
            count=count, listing=korean_listing, registered_nearby=registered
        )
        english = assert_english(
            korean,
            texts_en.preservation_detail_applies(
                count=count, listing=listing, registered_nearby=registered
            ),
        )
        assert ("There is 1 heritage site " in english) is (count == 1)
        assert ("site is not counted" in english) is (registered == 1)
        _both("preservation_detail_none", registered_nearby=registered)


def test_names_with_commas_are_separated_by_semicolons(monkeypatch: pytest.MonkeyPatch) -> None:
    from chigis.i18n import names

    monkeypatch.setitem(names.heritage_names(), "시험용 쉼표", "Test Stupa, Gyeongju")
    listing = texts_en.format_heritage_list([("시험용 쉼표", "보물"), ("시험용 유산 S1", "국보")])

    assert listing == "Test Stupa, Gyeongju (Treasure); Test heritage S1 (National Treasure)"


@pytest.mark.parametrize(("percent", "share"), [(55.0, "55.0%"), (100.0, "more than 99.9%")])
def test_a_zone_partly_outside(percent: float, share: str) -> None:
    korean = texts.warning_partly_outside(197_997.3, percent=percent)
    english = assert_english(korean, texts_en.warning_partly_outside(197_997.3, percent=percent))
    assert share in english


def test_the_rest_of_the_sentences() -> None:
    _both("designated_overlap_none_detail")
    _both("buried_heritage_detail")
    _both("warning_smaller_than_cell")
    _both("warning_partly_water", 12_345.6)
    _both("warning_excavation_exceeds", requested_m2=999_999.0, land_m2=14_400.4)
    _both("recommendation_note_high", "높음", 31.4)
    _both("recommendation_note_middle", "보통", 50.0)
    _both("recommendation_note_none", "높음", 0.0, "보통", 49.9)
    _both("recommendation_note_weak_data", "낮음", "높음", 95.1)


# --- 구역 분석 전체 ------------------------------------------------------------------------------


def _grid() -> list[dict[str, Any]]:
    """20 × 10칸. 서쪽은 위험도 높음, 가운데는 보통, 동쪽은 낮음. 북쪽 줄은 신뢰도가 낮다."""
    records = []
    for row in range(10):
        for col in range(20):
            risk = 90.0 if col < 6 else 70.0 if col < 12 else 20.0
            records.append(
                cell(
                    col,
                    row,
                    risk_score=risk,
                    data_confidence=10.0 if row >= 7 else 70.0,
                    prediction_uncertainty=40.0 if row >= 7 else 3.0,
                )
            )
    return records


def _cells(col: float, row: float, width: float, height: float) -> Polygon:
    """(col, row)번째 칸에서 시작하는 가로·세로(칸) 크기의 사각형."""
    return box(E + 100 * col, N + 100 * row, E + 100 * (col + width), N + 100 * (row + height))


def _context(heritage: Sequence[dict[str, Any]], *, water_cells: bool = False) -> ZoneContext:
    records = _grid()
    excluded = []
    if water_cells:
        records = [r for r in records if not (r["easting"] >= E + 1800)]
        excluded = [water(col, row) for col in (18, 19) for row in range(10)]
    return make_context(records, excluded=excluded, heritage=list(heritage))


def _sites(*designations: str, at: float = 1.0) -> list[dict[str, Any]]:
    return [
        site(f"S{n}", _cells(at + 0.3 * n, 1.0, 0.2, 0.2), designation=designation)
        for n, designation in enumerate(designations, start=1)
    ]


CONTEXTS: Final[dict[str, Callable[[], ZoneContext]]] = {
    "one": lambda: _context(_sites("사적")),
    "many": lambda: _context(_sites("국보", "보물", "사적", "천연기념물", "명승", "국보", "보물")),
    "mixed": lambda: _context(_sites("국가등록문화유산", "천연기념물", "시험용 종목")),
    "registered": lambda: _context(_sites("국가등록문화유산")),
    "far": lambda: _context(_sites("사적", at=80.0)),
    "none": lambda: _context([], water_cells=True),
}
# (문맥, 구역)
ZONES: Final[tuple[tuple[str, Polygon], ...]] = (
    ("one", _cells(1, 1, 3, 3)),  # 지정구역과 겹침
    ("one", _cells(4, 4, 2, 2)),  # 500m 안
    ("many", _cells(0, 0, 4, 4)),  # 여러 유산과 겹침
    ("mixed", _cells(1, 0.5, 2, 2)),  # 등록·자연·표에 없는 종목
    ("registered", _cells(1, 1, 2, 2)),  # 등록문화유산만
    ("registered", _cells(3, 1, 0.5, 0.5)),  # 등록문화유산만 가까이, 칸보다 작음
    ("far", _cells(1, 1, 2, 2)),  # 3km 밖, 위험도 높음
    ("far", _cells(7, 1, 2, 2)),  # 위험도 보통
    ("far", _cells(14, 1, 2, 2)),  # 신호 없음
    ("far", _cells(1, 7, 2, 2)),  # 자료 부족
    ("far", _cells(18, 1, 4, 2)),  # 분석 범위 밖에 걸침
    ("none", _cells(16.5, 1, 3, 3)),  # 수면에 걸침
    ("none", _cells(0, 0, 3, 3)),  # 3만㎡ 이상
)
_CONDITIONS: Final[tuple[dict[str, float], ...]] = (
    {},
    {"building_area_m2": 999_999.0, "excavation_depth_m": 3.0},
    {"building_area_m2": 100.0, "infrastructure_area_m2": 200.0, "floors_below": 2},
)


def _strings(result: ZoneAnalysis) -> Iterator[str]:
    for check in result.checks:
        yield check.title
        yield check.detail
        yield from (law.title for law in check.laws)
    yield result.recommendation.text
    yield from result.recommendation.notes
    yield from (warning.message for warning in result.warnings)
    for part in (result.inside, result.surroundings):
        yield from (item.name for item in part.types or [])
    yield from (item.name for item in result.terrain)


def test_every_development_type_and_position_is_analyzed_in_both_languages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: set[str] = set()

    def spy(name: str) -> Callable[..., Any]:
        original = getattr(texts_en, name)

        @wraps(original)
        def record(*args: Any, **kwargs: Any) -> Any:
            called.add(name)
            return original(*args, **kwargs)

        return record

    for name in FUNCTIONS:
        monkeypatch.setattr(texts_en, name, spy(name))
    contexts = {name: build() for name, build in CONTEXTS.items()}
    rules = rules_for("/api/v1/zones/analyze", 200)
    assert rules is not None
    keys: set[str] = set()
    codes: set[str] = set()

    for index, (context_name, polygon) in enumerate(ZONES):
        for number, development_type in enumerate(get_args(DevelopmentType)):
            conditions = _CONDITIONS[(index + number) % len(_CONDITIONS)]
            args: dict[str, Any] = {"development_type": development_type, **conditions}
            korean = analyze_polygon(contexts[context_name], polygon, **args)
            english = analyze_polygon_in("en", contexts[context_name], polygon, **args)

            for before, after in zip(_strings(korean), _strings(english), strict=True):
                assert_same_numbers(before, after)
            document = english.model_dump(mode="json")
            apply_rules(document, *rules)
            assert untranslated(document) == [], (context_name, index)
            assert [c.status for c in korean.checks] == [c.status for c in english.checks]
            assert korean.recommendation.key == english.recommendation.key
            assert [w.code for w in korean.warnings] == [w.code for w in english.warnings]
            keys.add(english.recommendation.key)
            codes.update(warning.code for warning in english.warnings)

    assert keys == set(get_args(RecommendationKey))
    assert codes == set(get_args(WarningCode))
    assert called == set(FUNCTIONS)


def test_the_korean_analysis_uses_the_korean_module() -> None:
    analysis = analyze_polygon(CONTEXTS["one"](), ZONES[0][1])

    assert analysis.checks[0].title == texts.CHECK_TITLES["area_threshold"]

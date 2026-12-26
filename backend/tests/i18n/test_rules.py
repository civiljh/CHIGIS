"""응답의 자리마다 정한 번역 방법: 이름 표, `name_ko`, 시대·낱말, 품질 검사."""

from typing import Any

import pytest

from chigis.i18n import names, report
from chigis.i18n.rules import apply_rules, rules_for
from chigis.i18n.templates import has_hangul
from tests.i18n.support import untranslated, use_synthetic_english


def _translate(path: str, document: Any, status: int = 200) -> Any:
    found = rules_for(path, status)
    assert found is not None
    apply_rules(document, *found)
    return document


@pytest.fixture(autouse=True)
def _synthetic(monkeypatch: pytest.MonkeyPatch) -> None:
    use_synthetic_english(monkeypatch)
    monkeypatch.setattr(report, "_reported", set())


def test_a_replaced_name_keeps_the_original_as_name_ko() -> None:
    site = {"name": "시험용 사적 1", "designation": "사적", "era": "시험 시대"}
    cell = _translate("/api/v1/cells/at", {"heritage": {"nearest": site, "overlaps": []}})

    assert cell["heritage"]["nearest"] == {
        "name": "Test Historic Site 1",
        "designation": "Historic Site",
        "era": "Test era",
        "name_ko": "시험용 사적 1",
    }


def test_an_unknown_name_stays_korean_without_name_ko() -> None:
    site = {"name": "표에 없는 시험용 유산", "designation": None, "era": None}
    cell = _translate("/api/v1/cells/at", {"heritage": {"nearest": site}})

    assert cell["heritage"]["nearest"] == {
        "name": "표에 없는 시험용 유산",
        "designation": None,
        "era": None,
    }


def test_people_temples_and_books_use_the_entity_table() -> None:
    entity = {"id": "person:고종", "name": "고종", "role": "왕", "dynasty": None, "place": None}
    graph = _translate("/api/v1/graph", {"result": {"entities": [entity]}})

    assert graph["result"]["entities"][0] == {
        "id": "person:고종",
        "name": "Gojong",
        "role": "Monarch",
        "dynasty": None,
        "place": None,
        "name_ko": "고종",
    }


def test_missing_parts_are_skipped() -> None:
    document = {"result": None, "available": False}

    assert _translate("/api/v1/embedding", dict(document)) == document


def test_road_names_in_quality_checks_stay_korean() -> None:
    check = {
        "check_id": "roads_named",
        "message": "도로 선의 이름이 모두 주소 목록에 있습니다.",
        "items": ["시험로"],
        "value": 1,
    }
    document = _translate("/api/v1/datasets", {"datasets": [{"quality": {"checks": [check]}}]})

    translated = document["datasets"][0]["quality"]["checks"][0]
    assert translated["message"] == "All road line names are in the address list."
    assert translated["items"] == ["시험로"]


@pytest.mark.parametrize("path", ["/api/v1/features", "/api/v1/health"])
def test_answers_without_text_are_left_alone(path: str) -> None:
    assert rules_for(path, 200) is None


def test_the_address_search_answer_is_never_read() -> None:
    assert rules_for("/api/v1/addresses/search", 200) is None
    assert rules_for("/api/v1/addresses/search", 422) is not None


def test_the_old_map_result_is_english_wherever_it_holds_text() -> None:
    result = {
        "title": "옛 지도에서 읽은 땅 쓰임",
        "classes": [{"id": "paddy", "name": "논", "legend": "畓 (논)"}],
        "symbols": [{"id": "trig", "name": "삼각점"}],
        "test": {"levels": [{"level": 1, "name": "낮음"}]},
        "covers": [{"id": "water", "name": "물"}],
        "changes": [{"id": 0, "name": "그대로"}],
        "notes": ["일제강점기에 군사 목적으로 만든 지도입니다."],
        "attribution": [],
        "license": "옛 지도: Public Domain Mark 1.0. 지금의 땅: ESA WorldCover 2021(CC BY 4.0). "
        "표고: Copernicus WorldDEM-30 이용 조건. 하천·시 경계: OpenStreetMap(ODbL 1.0).",
    }
    body = _translate("/api/v1/oldmap", {"available": True, "result": result})

    assert untranslated(body) == []
    empty = {"available": False, "result": None}
    assert _translate("/api/v1/oldmap", dict(empty)) == empty


def test_the_name_tables_have_no_empty_or_korean_names() -> None:
    for table in (names.heritage_names(), names.entity_names(), names.era_names()):
        assert table
        for korean, english in table.items():
            assert korean.strip(), (korean, english)
            assert english.strip(), (korean, english)
            assert not has_hangul(english), (korean, english)

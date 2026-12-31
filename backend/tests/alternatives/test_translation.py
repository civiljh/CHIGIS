"""번역 규칙을 기능별 모듈에서 모으는 방식과 대안의 규칙 (ADR-0014)."""

import pytest

from chigis.i18n import rules
from chigis.i18n.paths import alternatives, laws, literature, runs, timeline, workflow
from chigis.i18n.paths.base import PathRules


def test_the_same_address_in_two_tables_is_refused() -> None:
    with pytest.raises(ValueError, match="alternatives/analyze"):
        rules._collect([{"alternatives/analyze": {}}, {"alternatives/analyze": {}}])


def test_a_prefix_rule_covers_addresses_that_hold_a_value() -> None:
    table: PathRules = {
        "literature/": {"a": "text"},
        "literature/heritage/": {"title": "text"},
        "literature": {},
    }
    # 값이 든 주소 대신 앞부분이 이름이 된다(이름은 로그에 남는다).
    assert rules._find(table, "literature/heritage/00001") == (
        "literature/heritage",
        {"title": "text"},
    )
    assert rules._find(table, "literature/search") == ("literature", {"a": "text"})
    assert rules._find(table, "literature") == ("literature", {})
    assert rules._find(table, "laws") is None


def test_prefix_rules_of_the_modules_are_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules, "_ALL", {"literature/heritage/": {"title": "text"}})
    assert rules.rules_for("/api/v1/literature/heritage/00001", 200) == (
        "literature/heritage",
        {"title": "text"},
    )
    assert rules.rules_for("/api/v1/literature/other", 200) is None


@pytest.mark.parametrize(
    "module", [alternatives, laws, literature, runs, timeline, workflow], ids=lambda m: m.__name__
)
def test_every_module_table_is_collected(module: object) -> None:
    for path, table in module.PATHS.items():  # type: ignore[attr-defined]
        assert rules._ALL[path] == table


def test_an_alternative_translates_the_same_places_as_a_zone() -> None:
    zone = rules.rules_for("/api/v1/zones/analyze", 200)
    alternative = rules.rules_for("/api/v1/alternatives/analyze", 200)
    assert zone is not None
    assert alternative is not None
    assert alternative[0] == "alternatives/analyze"
    assert alternative[1] == zone[1]

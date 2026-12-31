"""응답의 어느 자리를 어떻게 옮길지. 여기에 없는 자리는 그대로 둔다.

그대로 두는 것: 주소, 국가유산청 설명 원문과 인용, 사용자가 붙인 이름, 파일 이름, 한자 이름,
`id`, `name_ko`, 구역 분석의 문장(`chigis.zone.texts_en`이 만든다). 주소 찾기의 결과
(`/addresses/search` 200)는 모두 주소와 사용자가 넣은 말이라 읽지도 않는다.

경로의 `[]`는 목록의 항목이다. 종류 `heritage`·`entity`는 이름 표로 옮기고 원래 이름을 `name_ko`로
덧붙이며, `era`·`term`은 시대·낱말 표로 옮긴다. `text`는 문장 틀(`phrasebook`)로 옮긴다.

아래의 주소 밖에, 기능별 규칙은 `i18n.paths`의 모듈에 둔다.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from chigis.api.paths import API_V1_PREFIX
from chigis.i18n import names
from chigis.i18n.paths import alternatives, laws, literature, runs, timeline, workflow
from chigis.i18n.paths.base import Kind as Kind
from chigis.i18n.paths.base import PathRules, class_rules, heritage_rules
from chigis.i18n.paths.base import Rules as Rules
from chigis.i18n.phrasebook import phrasebook
from chigis.i18n.report import note_untranslated

_NAME_TABLES: Final[Mapping[Kind, Callable[[], Mapping[str, str]]]] = {
    "heritage": names.heritage_names,
    "entity": names.entity_names,
    "era": names.era_names,
    "term": names.term_names,
}
# 원래 이름을 `name_ko`로 덧붙이는 종류
_KEEPS_ORIGINAL: Final = frozenset({"heritage", "entity"})
# 항목이 주소(도로 이름)인 품질 검사
_ADDRESS_CHECKS: Final = frozenset({"roads_named"})

_CELL: Final[Rules] = {
    "risk.label": "text",
    "environment.label": "text",
    "confidence.label": "text",
    "uncertainty.label": "text",
    "confidence.deductions[].label": "text",
    "types[].name": "text",
    "types[].label": "text",
    "types[].components[].name": "text",
    "types[].components[].factors[].name": "text",
    "types[].components[].grades[].name": "text",
    "types[].components[].source.title": "text",
    "terrain[].name": "text",
    "missing_inputs[].name": "text",
    **heritage_rules("heritage.overlaps[]"),
    **heritage_rules("heritage.nearest"),
    "warnings[].message": "text",
    "limitations[]": "text",
}

_ZONE: Final[Rules] = {
    **class_rules(
        *(
            f"{part}.{metric}"
            for part in ("inside", "surroundings")
            for metric in ("risk", "environment", "confidence", "uncertainty", "types[]")
        )
    ),
    **heritage_rules("heritage.overlaps[]"),
    **heritage_rules("heritage.nearby[]"),
    **heritage_rules("heritage.nearest"),
    "limitations[]": "text",
}

_META: Final[Rules] = {
    "study_area.name": "text",
    "metrics[].name": "text",
    "metrics[].description": "text",
    "metrics[].classes[].label": "text",
    "heritage_types[].name": "text",
    "validation.method": "text",
    "validation.comparisons[].name": "text",
    "validation.findings[]": "text",
    "validation.caveats[]": "text",
    "limitations[]": "text",
    "sources[].title": "text",
    "sources[].attribution[]": "text",
    "missing_inputs[].name": "text",
    "missing_inputs[].reason": "text",
    "model_comparison.models[].name": "text",
    "model_comparison.models[].settings.combine": "text",
    "model_comparison.adoption.rule": "text",
    "model_comparison.adoption.models[].reasons[]": "text",
    "model_comparison.findings[]": "text",
    "model_comparison.caveats[]": "text",
}

_DATASETS: Final[Rules] = {
    "datasets[].title": "text",
    "datasets[].source_org": "text",
    "datasets[].license": "text",
    "datasets[].attribution[]": "text",
    "datasets[].record_unit": "text",
    "datasets[].notes": "text",
    "datasets[].spatial_resolution": "text",
    "datasets[].valid_time": "text",
    "datasets[].crs": "text",
    "datasets[].spatial_extent": "text",
    "datasets[].processing_crs": "text",
    "datasets[].processing": "text",
    "datasets[].position_error": "text",
    "datasets[].purpose": "text",
    "datasets[].exclusion_reason": "text",
    "datasets[].problem": "text",
    "datasets[].quality.checks[]": "checks",
}

_GRAPH: Final[Rules] = {
    **heritage_rules("result.heritage[]"),
    "result.entities[].name": "entity",
    "result.entities[].role": "term",
    "result.entities[].dynasty": "term",
    "result.entities[].place": "term",
    "result.entities[].category": "term",
    "result.summary.ambiguous_names[].name": "entity",
    "result.notes[]": "text",
}

_ERROR: Final[Rules] = {
    "error.message": "text",
    "error.details.reason": "text",
    "error.details[].reason": "text",
}

# `/api/v1` 아래의 경로별 규칙(성공 응답). 없는 경로는 옮기지 않는다.
_BY_PATH: Final[PathRules] = {
    "meta": _META,
    "datasets": _DATASETS,
    "history-map": {
        "map.title": "text",
        "map.attribution[]": "text",
        "map.notes[]": "text",
    },
    "georef": {
        "result.title": "text",
        "result.transforms[].name": "text",
        "result.trial.name": "text",
        "result.verification.statement": "text",
        "result.verification.note": "text",
        "result.notes[]": "text",
        "result.attribution[]": "text",
    },
    "georef/fit": {"transforms[].name": "text", "transforms[].reason": "text"},
    "graph": _GRAPH,
    "embedding": {
        "result.source.title": "text",
        "result.models[].name": "text",
        "result.models[].description": "text",
        "result.models[].settings.class_weight_total": "text",
        "result.adoption.rule": "text",
        "result.adoption.models[].reasons[]": "text",
        "result.adoption.not_applied[].reason": "text",
        "result.findings[]": "text",
        "result.caveats[]": "text",
    },
    "addresses": {
        "result.sources[].title": "text",
        "result.sources[].source_org": "text",
        "result.sources[].license": "text",
        "result.sources[].attribution[]": "text",
        "result.sources[].valid_time": "text",
        "result.notes[]": "text",
    },
    "oldmap": {
        "result.title": "text",
        "result.classes[].name": "text",
        "result.classes[].legend": "text",
        "result.symbols[].name": "text",
        "result.test.levels[].name": "text",
        "result.covers[].name": "text",
        "result.changes[].name": "text",
        "result.notes[]": "text",
        "result.attribution[]": "text",
        "result.license": "text",
    },
    "zones/analyze": _ZONE,
    "heritage-names": {"note": "text"},
}


def _collect(tables: Sequence[PathRules]) -> PathRules:
    """규칙 표를 모은다. 같은 주소가 두 표에 있으면 한쪽이 조용히 사라지므로 오류를 낸다."""
    collected: dict[str, Rules] = {}
    for table in tables:
        for path, rules in table.items():
            if path in collected:
                raise ValueError(f"번역 규칙의 주소가 겹칩니다: {path}")
            collected[path] = rules
    return collected


def _find(table: PathRules, name: str) -> tuple[str, Rules] | None:
    """주소의 (규칙 이름, 규칙). 같은 주소가 없으면 `/`로 끝나는 앞부분 가운데 가장 긴 것.

    규칙 이름은 로그에 남으므로 값이 든 주소 대신 앞부분을 쓴다.
    """
    if name in table:
        return name, table[name]
    prefixes = [key for key in table if key.endswith("/") and name.startswith(key)]
    if not prefixes:
        return None
    prefix = max(prefixes, key=len)
    return prefix.removesuffix("/"), table[prefix]


_ALL: Final = _collect(
    [
        _BY_PATH,
        alternatives.PATHS,
        laws.PATHS,
        literature.PATHS,
        runs.PATHS,
        timeline.PATHS,
        workflow.PATHS,
    ]
)


def rules_for(path: str, status: int) -> tuple[str, Rules] | None:
    """응답에 적용할 (규칙 이름, 규칙). 옮길 것이 없으면 None."""
    if status >= 400:
        return "error", _ERROR
    name = path.removeprefix(f"{API_V1_PREFIX}/")
    if name.startswith("cells/"):
        return "cell", _CELL
    return _find(_ALL, name)


def apply_rules(document: Any, name: str, rules: Rules) -> None:
    """`document`(JSON을 읽은 값)를 규칙의 자리만 영어로 고친다."""
    for path, kind in rules.items():
        steps = path.replace("[]", ".[]").split(".")
        _walk(document, steps, kind, f"{name}:{path}")


def _walk(node: Any, steps: list[str], kind: Kind, location: str) -> None:
    head, rest = steps[0], steps[1:]
    if head == "[]":
        if isinstance(node, list):
            for index, item in enumerate(node):
                if rest:
                    _walk(item, rest, kind, location)
                else:
                    node[index] = _value(item, kind, location)
    elif isinstance(node, dict) and head in node:
        if rest:
            _walk(node[head], rest, kind, location)
        else:
            _field(node, head, kind, location)


def _field(node: dict[str, Any], key: str, kind: Kind, location: str) -> None:
    original = node[key]
    node[key] = _value(original, kind, location)
    # 이름이 바뀐 때만 원래 이름을 덧붙인다(옮기지 못하면 이름 자리가 한국어 그대로다).
    if kind in _KEEPS_ORIGINAL and key == "name" and node[key] != original:
        node["name_ko"] = original


def _value(value: Any, kind: Kind, location: str) -> Any:
    if kind == "checks":
        _check(value, location)
        return value
    if not isinstance(value, str):
        return value
    english = phrasebook().translate(value) if kind == "text" else _NAME_TABLES[kind]().get(value)
    if english is None:
        note_untranslated(location)
        return value
    return english


def _check(check: Any, location: str) -> None:
    """품질 검사 하나: 설명, 기대값, 항목, 값(하천 이름 목록)."""
    if not isinstance(check, dict):
        return
    for field in ("message", "expected"):
        if isinstance(check.get(field), str):
            check[field] = _value(check[field], "text", f"{location}.{field}")
    lists = ["value"] if check.get("check_id") in _ADDRESS_CHECKS else ["items", "value"]
    for field in lists:
        if isinstance(check.get(field), list):
            check[field] = [_value(item, "text", f"{location}.{field}[]") for item in check[field]]

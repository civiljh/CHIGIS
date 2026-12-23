"""응답의 키, 키 순서, 값의 종류가 docs/API.md 6장의 예시와 같은지 확인한다.

예시의 `"…"` 키는 앞서 나온 예시(3장의 `analysis`, 6장 요청의 `conditions`)로 풀고, 비어 있는
`{}`와 `[]`는 `inside`의 채워진 모양으로 비교한다. 분석에 쓰는 자료는 모두 시험용 인공 값이다.
"""

import json
import re
from datetime import UTC, datetime
from typing import Any, get_args

import pytest
from shapely.geometry import box

from chigis.zone.analyze import analyze_zone
from chigis.zone.context import ZoneContext
from chigis.zone.models import (
    CheckKey,
    CheckStatus,
    RecommendationKey,
    WarningCode,
    ZoneRequest,
)
from tests.zone.support import (
    BASE_E,
    BASE_N,
    api_json_blocks,
    api_section,
    cell,
    make_context,
    site,
    water,
)

NOW = datetime(2026, 12, 26, 3, 0, tzinfo=UTC)
# 예시 요청의 삼각형(129.21–129.22°, 35.83–35.84°)의 꼭짓점은 격자 원점에서 (-544, -372),
# (359, -356), (339, 753)m다. 동쪽 끝(200m 밖)은 격자 밖으로 남기고, 그 서쪽 몇 칸은 수면으로 둔다.
COLUMNS = range(-10, 2)
ROWS = range(-6, 9)
WATER = {(1, 1), (1, 2), (1, 3)}


def _context() -> ZoneContext:
    cells = [
        # 동북쪽일수록 높다. '높음'(85점) 이상인 칸이 있어야 avoidable_by_layout에 값이 생긴다.
        cell(col, row, risk_score=min(99, 45 + 3 * (col + 10) + 2 * (row + 6)))
        for col in COLUMNS
        for row in ROWS
        if (col, row) not in WATER
    ]
    e, n = BASE_E, BASE_N
    core = box(e, n, e + 80, n + 80)  # 삼각형 안
    around = box(e - 40, n - 40, e + 120, n + 120).difference(core)
    west = box(e - 500, n, e - 440, n + 60)  # 빗변의 서쪽, 구역 밖 200m 안팎
    heritage = [
        site("T1", core, heritage_type="tomb", era="시험 시대"),
        site("T1", around, zone_kind="protection", heritage_type="tomb", era="시험 시대"),
        site("T2", west, designation="보물", heritage_type="buddhist"),
    ]
    return make_context(
        cells,
        excluded=[water(col, row) for col, row in sorted(WATER)],
        heritage=heritage,
        limitations=("시험용 한계",),
        source_ids=("khs_designated_boundary",),
    )


@pytest.fixture(scope="module")
def response() -> dict[str, Any]:
    body = api_json_blocks(6)[0]
    body["conditions"]["building_area_m2"] = 90_000_000  # 육지보다 넓게 넣어 안내가 나오게 한다
    result = analyze_zone(ZoneRequest.model_validate(body), _context(), NOW)
    dumped = json.loads(json.dumps(result.model_dump(mode="json"), allow_nan=False))
    assert isinstance(dumped, dict)
    return dumped


@pytest.fixture(scope="module")
def example() -> dict[str, Any]:
    document = api_json_blocks(6)[1]
    assert isinstance(document, dict)
    return document


def _references() -> dict[str, dict[str, Any]]:
    """`"…"` 키가 가리키는 모양."""
    meta = api_json_blocks(3)[0]["analysis"]
    request = api_json_blocks(6)[0]["conditions"]
    return {"analysis": meta, "impact.conditions": request}


def _same_kind(actual: Any, expected: Any, path: str) -> None:
    """예시에 값이 있는 곳은 `null`도 안 된다."""
    if expected is None:  # 예시가 null인 곳(`era`)은 글자이거나 null
        assert actual is None or isinstance(actual, str), path
    elif isinstance(expected, bool):
        assert isinstance(actual, bool), f"{path}: {actual!r}"
    elif isinstance(expected, int | float):
        assert isinstance(actual, int | float), f"{path}: {actual!r}"
        assert not isinstance(actual, bool), f"{path}: {actual!r}"
    elif isinstance(expected, str):
        assert isinstance(actual, str), f"{path}: {actual!r}"
    else:
        raise AssertionError(f"{path}: 예시의 값을 알 수 없습니다: {expected!r}")


def _compare(actual: Any, expected: Any, inside: dict[str, Any], path: str) -> None:
    references = _references()
    if isinstance(expected, dict):
        if not expected:  # surroundings의 빈 {}: inside의 같은 이름과 모양이 같다
            expected = inside[path.rsplit(".", 1)[-1]]
        if "…" in expected:
            reference = references[path]
            assert list(actual) == list(reference), path
            return
        assert isinstance(actual, dict), path
        assert list(actual) == list(expected), f"{path}: {list(actual)} != {list(expected)}"
        for key, value in expected.items():
            _compare(actual[key], value, inside, f"{path}.{key}" if path else key)
    elif isinstance(expected, list):
        assert isinstance(actual, list), path
        if not expected:  # environment·types·confidence·uncertainty의 빈 []
            name = path.rsplit(".", 1)[-1]
            expected = [inside["risk"]["classes"][0]] if name == "classes" else inside[name]
        if isinstance(expected[0], int | float) and path == "zone.bounds":
            assert len(actual) == len(expected), path
        assert actual, f"{path}: 비교할 항목이 있어야 합니다."
        for index, item in enumerate(actual):
            _compare(item, expected[0], inside, f"{path}[{index}]" if index else path)
    else:
        _same_kind(actual, expected, path)


def test_the_response_has_the_keys_and_kinds_of_the_example(
    response: dict[str, Any], example: dict[str, Any]
) -> None:
    _compare(response, example, example["inside"], "")


def test_the_scenario_fills_every_list_the_example_describes(response: dict[str, Any]) -> None:
    heritage = response["heritage"]
    assert [item["zone"] for item in heritage["overlaps"]] == ["designated", "protection"]
    assert [item["code"] for item in heritage["nearby"]] == ["T2"]
    assert heritage["nearest"]["code"] == "T1"
    assert response["zone"]["excluded_area_m2"] > 0
    assert response["zone"]["outside_area_m2"] > 0
    assert [warning["code"] for warning in response["warnings"]] == [
        "zone_partly_water",
        "zone_partly_outside",
        "excavation_exceeds_zone",
    ]
    assert response["surroundings"]["risk"] is not None
    assert response["surroundings"]["area_m2"] > 0
    assert [item["key"] for item in response["checks"]] == [
        "area_threshold",
        "designated_overlap",
        "preservation_area",
        "buried_heritage_area",
    ]


def test_every_part_of_the_surroundings_looks_like_the_inside(
    response: dict[str, Any],
) -> None:
    inside, around = response["inside"], response["surroundings"]

    for name in ("risk", "environment", "confidence", "uncertainty"):
        assert list(around[name]) == list(inside[name])
        assert list(around[name]["classes"][0]) == list(inside[name]["classes"][0])
    assert [list(item) for item in around["types"]] == [list(item) for item in inside["types"]]
    assert list(around) == ["buffer_m", *list(inside)[:1], *list(inside)[1:]]


def test_the_documented_codes_match_the_models_in_order() -> None:
    section = api_section(6)
    warning_table = section.split("| `warnings[].code` | 언제 |")[1]
    check_keys = section.split("- `checks`의 `key`:")[1].split("\n")[0]
    status_line = section.split("- `checks[].status`는")[1].split("\n")[0]
    recommendation_keys = section.split("- `recommendation.key`:")[1].split("\n")[0]

    assert list(get_args(WarningCode)) == re.findall(r"^\| `(\w+)` \|", warning_table, re.MULTILINE)
    assert list(get_args(CheckKey)) == re.findall(r"`(\w+)`", check_keys)
    assert list(get_args(CheckStatus)) == re.findall(r"`(\w+)`", status_line)
    assert list(get_args(RecommendationKey)) == re.findall(r"`(\w+)`", recommendation_keys)

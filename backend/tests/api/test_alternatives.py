"""개발 대안 분석 `POST /api/v1/alternatives/analyze` (ADR-0019). 값은 모두 시험용 인공 값이다.

계산은 `tests/alternatives`가 확인하므로 여기서는 저장소의 자료가 연결되는지, 응답의 모양과 오류,
영어판, 로그를 확인한다.
"""

import inspect
import logging
from pathlib import Path
from typing import Any, Final

import pytest
from fastapi.testclient import TestClient

from chigis.alternatives.errors import (
    MESSAGE_TOO_COMPLEX,
    MESSAGE_TOO_FRAGMENTED,
    MESSAGE_TOO_LARGE,
)
from chigis.api import alternatives
from chigis.i18n import report
from chigis.i18n.phrasebook import phrasebook
from tests.alternatives.support import comb_ring, zone_body
from tests.api.support import assert_same_shape, client_for, strict_json
from tests.i18n.support import (
    SYNTHETIC_WORLD_PHRASES,
    assert_english,
    untranslated,
    use_synthetic_english,
)
from tests.store import support

URL = "/api/v1/alternatives/analyze"
ZONE_URL = "/api/v1/zones/analyze"
E, N = support.BASE_E, support.BASE_N
PRIVATE_NAME = "로그에 남으면 안 되는 이름"

# ADR-0019와 작업 지시의 예시: 키의 순서와 값의 종류를 견준다(값 자체는 보지 않는다).
EXAMPLE: Final = {
    "alternative": {
        "name": "대안 A",
        "zone_count": 2,
        "area_m2": 52340.5,
        "sum_area_m2": 55000.0,
        "overlap_area_m2": 2659.5,
        "perimeter_m": 980.2,
        "center": {"lon": 129.2167, "lat": 35.8333},
        "bounds": [129.21, 35.83, 129.22, 35.84],
        "analyzed_area_m2": 51000.0,
        "excluded_area_m2": 1340.5,
        "outside_area_m2": 0.0,
        "cell_count": 9,
    },
    "impact": {
        "excavation_area_m2": 30000.0,
        "zones_assumed": 1,
        "excavation_volume_m3": 120000.0,
        "zones_without_depth": 1,
        "high_risk_area_m2": 21000.0,
        "excavation_in_high_risk_m2": {"min": 0.0, "max": 15000.0},
        # '높음' 이상 구간이 없으면 null이다(시험용 세계의 이 구역들이 그렇다).
        "avoidable_by_layout": None,
    },
    "opinion": {"key": "onsite_review_first", "text": "…", "zone_indexes": [1]},
    "zones": {
        "index": 0,
        "name": "1단계",
        "area_m2": 20000.0,
        "analyzed_area_m2": 20000.0,
        "risk_mean": 70.1,
        "risk_max": 93.4,
        "high_risk_percent": 40.0,
        "confidence_mean": 55.0,
        "uncertainty_mean": 12.0,
        "heritage_overlap_count": 1,
        "recommendation": None,
        "impact": None,
        "warnings": None,
    },
    "warnings": {"code": "zones_overlap", "message": "…"},
}
TOP_KEYS: Final = [
    "analysis",
    "analyzed_at",
    "alternative",
    "inside",
    "surroundings",
    "heritage",
    "terrain",
    "impact",
    "opinion",
    "checks",
    "zones",
    "warnings",
    "limitations",
    "law_checked_on",
    "source_ids",
]


def _ring(west: float, south: float, east: float, north: float) -> list[list[float]]:
    corners = [(west, south), (east, south), (east, north), (west, north), (west, south)]
    return [list(support.lonlat(E + x, N + y)) for x, y in corners]


def _zone(ring: list[list[float]], name: str = "1단계", **conditions: Any) -> dict[str, Any]:
    return {
        "name": name,
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "conditions": {"development_type": "housing", **conditions},
    }


# 사적 1에 걸친 구역, 보물 2에 걸친 구역, 두 구역에 걸쳐 겹치는 구역
FIRST: Final = _zone(_ring(110, 110, 390, 390), building_area_m2=10_000, excavation_depth_m=2)
SECOND: Final = _zone(_ring(450, 90, 650, 290), "2단계")
THIRD: Final = _zone(_ring(350, 250, 500, 420), "3단계")


def _request(*zones: dict[str, Any], **changes: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"name": "시험용 대안", "zones": list(zones or (FIRST, SECOND))}
    body.update(changes)
    return body


def _post(client: TestClient, body: dict[str, Any], language: str = "ko") -> Any:
    response = client.post(URL, json=body, headers={"Accept-Language": language})
    assert response.status_code == 200, response.text
    return strict_json(response.text)


def test_an_alternative_is_analyzed_with_the_current_result(built: TestClient) -> None:
    body = _post(built, _request(FIRST, SECOND, THIRD))

    assert list(body) == TOP_KEYS
    for key in ("alternative", "impact", "opinion"):
        assert_same_shape(EXAMPLE[key], body[key], key)
    for zone in body["zones"]:
        assert_same_shape(EXAMPLE["zones"], zone, "zones[]")
    for warning in body["warnings"]:
        assert_same_shape(EXAMPLE["warnings"], warning, "warnings[]")
    assert body["analysis"] == built.get("/api/v1/meta").json()["analysis"]
    assert body["alternative"]["name"] == "시험용 대안"
    assert body["alternative"]["zone_count"] == 3
    assert [zone["name"] for zone in body["zones"]] == ["1단계", "2단계", "3단계"]
    assert {h["code"] for h in body["heritage"]["overlaps"]} == {"S1", "S2"}
    assert body["opinion"]["key"] == "consult_first"
    assert body["surroundings"]["buffer_m"] == 500
    assert body["analyzed_at"].endswith("Z")


def test_one_zone_matches_the_zone_analysis_route(built: TestClient) -> None:
    zone = built.post(
        ZONE_URL,
        json={**FIRST, "name": "시험용 구역", "buffer_m": 500},
        headers={"Accept-Language": "en"},
    ).json()
    alternative = _post(built, _request(FIRST), language="en")

    for key in ("analysis", "inside", "surroundings", "heritage", "terrain", "checks"):
        assert alternative[key] == zone[key], key
    for key in ("limitations", "source_ids", "law_checked_on"):
        assert alternative[key] == zone[key], key
    [summary] = alternative["zones"]
    for key in ("recommendation", "impact", "warnings"):
        assert summary[key] == zone[key], key
    for key in ("area_m2", "perimeter_m", "center", "bounds", "cell_count", "analyzed_area_m2"):
        assert alternative["alternative"][key] == zone["zone"][key], key


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(_request(zones=[]), id="no-zones"),
        pytest.param(_request(*[FIRST] * 11), id="eleven-zones"),
        pytest.param(_request(name=""), id="empty-name"),
        pytest.param(_request(name="가" * 51), id="long-name"),
        pytest.param(_request(buffer_m=50), id="small-buffer"),
        pytest.param(_request(note="x"), id="unknown-key"),
        pytest.param(_request({**FIRST, "buffer_m": 500}), id="unknown-zone-key"),
        pytest.param(_request({**FIRST, "name": ""}), id="empty-zone-name"),
    ],
)
def test_wrong_requests_are_validation_errors(built: TestClient, body: dict[str, Any]) -> None:
    response = built.post(URL, json=body)

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "validation_error"


def test_ten_zones_with_the_same_name_are_accepted(built: TestClient) -> None:
    body = _post(built, _request(*[FIRST] * 10, name="가" * 50))
    assert body["alternative"]["zone_count"] == 10
    assert body["opinion"]["zone_indexes"] == list(range(10))


@pytest.mark.parametrize(
    ("zones", "code", "details"),
    [
        pytest.param(
            [FIRST, _zone(_ring(810, 10, 890, 90))],
            "zone_not_analyzable",
            {"zone_index": 1},
            id="water-only",
        ),
        pytest.param(
            [_zone(_ring(100, 100, 105, 105))], "zone_too_small", {"zone_index": 0}, id="tiny"
        ),
        pytest.param(
            [FIRST, SECOND, _zone(_ring(100, 100, 300, 300)[:3])],
            "zone_invalid_geometry",
            {
                "reason": "고리에는 점이 4개 이상(마지막 점은 첫 점과 같음) 필요합니다.",
                "zone_index": 2,
            },
            id="open-ring",
        ),
    ],
)
def test_a_zone_error_says_which_zone(
    built: TestClient, zones: list[dict[str, Any]], code: str, details: dict[str, Any]
) -> None:
    response = built.post(URL, json=_request(*zones))

    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert (error["code"], error["details"]) == (code, details)


@pytest.fixture
def english(monkeypatch: pytest.MonkeyPatch) -> None:
    use_synthetic_english(monkeypatch, list(SYNTHETIC_WORLD_PHRASES))
    monkeypatch.setattr(report, "_reported", set())


@pytest.mark.usefixtures("english")
def test_the_english_answer_has_no_korean(built: TestClient) -> None:
    body = _request(
        {**FIRST, "name": "Phase 1"},
        {**SECOND, "name": "Phase 2"},
        {**THIRD, "name": "Phase 3"},
        name="Plan A",
    )
    korean = _post(built, body)
    english = _post(built, body, language="en")

    assert untranslated(english) == []
    assert english["alternative"] == korean["alternative"]
    assert english["impact"] == korean["impact"]
    assert [w["code"] for w in english["warnings"]] == [w["code"] for w in korean["warnings"]]
    for korean_check, english_check in zip(korean["checks"], english["checks"], strict=True):
        assert_english(korean_check["detail"], english_check["detail"])
    for korean_warning, english_warning in zip(
        korean["warnings"], english["warnings"], strict=True
    ):
        assert_english(korean_warning["message"], english_warning["message"])
    assert english["checks"][0]["detail"].startswith(
        ("Each zone on its own", "Combined, the", "Even combined")
    )


@pytest.mark.parametrize(
    "message", [MESSAGE_TOO_COMPLEX, MESSAGE_TOO_LARGE, MESSAGE_TOO_FRAGMENTED]
)
def test_the_alternative_errors_have_english(message: str) -> None:
    assert_english(message, phrasebook().translate(message))


@pytest.mark.parametrize(
    ("zones", "code", "english"),
    [
        pytest.param(
            [_zone([[129.0, 35.7], [129.3, 35.7], [129.3, 36.0], [129.0, 36.0], [129.0, 35.7]])]
            * 3,
            "alternative_too_complex",
            "The zones of the alternative are too complex.",
            id="too-long",
        ),
        pytest.param(
            [
                _zone(_ring(-7500, -4000, 500, 4000)),
                _zone(_ring(501, -4000, 8501, 4000)),
            ],
            "alternative_too_large",
            "The combined area of the alternative's zones is too large.",
            id="too-large",
        ),
    ],
)
def test_the_limits_of_the_whole_alternative(
    built: TestClient, zones: list[dict[str, Any]], code: str, english: str
) -> None:
    response = built.post(URL, json=_request(*zones), headers={"Accept-Language": "en"})

    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert (error["code"], error["details"]) == (code, None)
    assert error["message"].startswith(english)


def _crossing_combs(teeth: int) -> list[dict[str, Any]]:
    """격자 원점에서 100m 떨어진 자리에 엇갈려 놓은 빗 두 개."""
    return [zone_body(comb_ring(100, 100, teeth, vertical=vertical)) for vertical in (False, True)]


@pytest.mark.parametrize(
    ("language", "message"),
    [
        ("ko", MESSAGE_TOO_FRAGMENTED),
        (
            "en",
            "The zones overlap in too many small pieces to be combined. "
            "Simplify the shapes where they overlap.",
        ),
    ],
)
def test_zones_that_cross_in_too_many_pieces_are_refused(
    built: TestClient, language: str, message: str
) -> None:
    # 이 120개짜리 빗 둘은 966점이지만 합치면 6만 점이 넘는다.
    headers = {"Accept-Language": language}
    response = built.post(URL, json=_request(*_crossing_combs(120)), headers=headers)

    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert (error["code"], error["details"]) == ("alternative_too_complex", None)
    assert error["message"] == message


def test_zones_that_cross_within_the_limit_are_analyzed(built: TestClient) -> None:
    # 60개짜리 빗 둘(486점)은 합치면 1만 6천 점쯤이다.
    result = _post(built, _request(*_crossing_combs(60)))

    assert result["alternative"]["zone_count"] == 2
    assert result["alternative"]["overlap_area_m2"] > 0


def test_without_a_result_it_is_not_ready(empty_dir: Path) -> None:
    response = client_for(empty_dir).post(URL, json=_request())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "data_not_ready"


def test_the_route_runs_in_a_thread() -> None:
    # async 함수라면 긴 계산이 다른 요청을 막는다.
    assert not inspect.iscoroutinefunction(alternatives.post_alternative_analysis)


def test_an_unexpected_error_does_not_log_the_zones(
    built: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(request: Any, *_: Any) -> None:
        raise RuntimeError(f"{request.name} {request.zones[0].geometry.coordinates}")

    monkeypatch.setattr(alternatives, "analyze_alternative", explode)

    with caplog.at_level(logging.DEBUG):
        response = built.post(URL, json=_request(name=PRIVATE_NAME))

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    logged = "\n".join(caplog.text.splitlines())
    assert "RuntimeError" in logged
    assert PRIVATE_NAME not in logged
    assert "129." not in logged
    assert PRIVATE_NAME not in response.text

"""개발 구역 분석 `POST /api/v1/zones/analyze` (docs/API.md 6장). 값은 모두 시험용 인공 값이다.

응답의 모양과 계산은 `tests/zone`이 확인하므로 여기서는 저장소의 자료가 제대로 연결되는지,
오류 응답과 로그를 확인한다.
"""

import inspect
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from chigis.api import zones
from chigis.zone.analyze import analyze_zone
from chigis.zone.texts import ZONE_LIMITATIONS
from tests.api.support import client_for, strict_json
from tests.store import support
from tests.zone.support import api_json_blocks

URL = "/api/v1/zones/analyze"
E, N = support.BASE_E, support.BASE_N
PRIVATE_NAME = "로그에 남으면 안 되는 구역 이름"


def _ring(west: float, south: float, east: float, north: float) -> list[list[float]]:
    corners = [(west, south), (east, south), (east, north), (west, north), (west, south)]
    return [list(support.lonlat(E + x, N + y)) for x, y in corners]


def _request(ring: list[list[float]] | None = None, **changes: Any) -> dict[str, Any]:
    body = api_json_blocks(6)[0]
    body["name"] = "시험용 검토 구역"
    # 격자 경계에서 10m 안쪽이라 (1,1)–(3,3) 아홉 칸에만 걸친다.
    body["geometry"] = {"type": "Polygon", "coordinates": [ring or _ring(110, 110, 390, 390)]}
    body.update(changes)
    assert isinstance(body, dict)
    return body


def test_a_zone_is_analyzed_with_the_current_result(built: TestClient) -> None:
    response = built.post(URL, json=_request())

    assert response.status_code == 200, response.text
    body = strict_json(response.text)
    # 모양 전체는 tests/zone이 확인하므로 경로를 거쳐도 같은 항목이 나오는지만 본다.
    assert list(body) == list(api_json_blocks(6)[1])
    assert body["analysis"]["analysis_id"] == support.DEFAULT_ID
    assert body["analysis"] == built.get("/api/v1/meta").json()["analysis"]
    assert body["zone"]["name"] == "시험용 검토 구역"
    assert body["zone"]["cell_count"] == 9
    assert body["zone"]["area_m2"] == pytest.approx(78_400, rel=0.01)
    assert [(h["code"], h["zone"]) for h in body["heritage"]["overlaps"]] == [
        ("S1", "designated"),
        ("S1", "protection"),
    ]
    assert body["limitations"] == list(dict.fromkeys([*support.LIMITATIONS, *ZONE_LIMITATIONS]))
    assert body["source_ids"] == list(support.SOURCE_IDS)
    analyzed_at = datetime.fromisoformat(body["analyzed_at"])
    assert analyzed_at.microsecond == 0
    assert body["analyzed_at"].endswith("Z")


@pytest.mark.parametrize(
    ("ring", "code"),
    [
        pytest.param(
            [[126.97, 37.56], [126.98, 37.56], [126.98, 37.57], [126.97, 37.56]],
            "zone_outside_study_area",
            id="seoul",
        ),
        pytest.param(_ring(100, 100, 105, 105), "zone_too_small", id="tiny"),
        pytest.param(_ring(0, 0, 20_000, 20_000), "zone_too_large", id="huge"),
        pytest.param(
            [
                *_ring(100, 100, 300, 300)[:1],
                list(support.lonlat(E + 300, N + 300)),
                list(support.lonlat(E + 300, N + 100)),
                list(support.lonlat(E + 100, N + 300)),
                *_ring(100, 100, 300, 300)[:1],
            ],
            "zone_invalid_geometry",
            id="bow-tie",
        ),
        pytest.param(_ring(810, 10, 890, 90), "zone_not_analyzable", id="water-only"),
    ],
)
def test_zone_errors(built: TestClient, ring: list[list[float]], code: str) -> None:
    response = built.post(URL, json=_request(ring))

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"conditions": None}, id="no-conditions"),
        pytest.param({"buffer_m": 50}, id="small-buffer"),
        pytest.param({"name": ""}, id="empty-name"),
    ],
)
def test_wrong_requests_are_validation_errors(built: TestClient, change: dict[str, Any]) -> None:
    response = built.post(URL, json=_request(**change))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_without_a_result_it_is_not_ready(empty_dir: Path) -> None:
    response = client_for(empty_dir).post(URL, json=_request())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "data_not_ready"


def test_a_broken_context_is_not_ready(tmp_path: Path) -> None:
    support.build_world(tmp_path, support.World(sites=[support.Site("X", "시험용", _bow_tie())]))

    response = client_for(tmp_path).post(URL, json=_request())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "data_not_ready"


def _bow_tie() -> Any:
    from shapely.geometry import Polygon

    return Polygon([(E, N), (E + 50, N + 50), (E + 50, N), (E, N + 50)])


def test_the_route_runs_in_a_thread() -> None:
    # async 함수라면 긴 계산이 다른 요청을 막는다.
    assert not inspect.iscoroutinefunction(zones.post_zone_analysis)


def test_a_slow_analysis_does_not_block_other_requests(
    built_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = threading.Event(), threading.Event()

    def slow(*args: Any, **kwargs: Any) -> Any:
        started.set()
        assert release.wait(timeout=30)
        return analyze_zone(*args, **kwargs)

    monkeypatch.setattr(zones, "analyze_zone", slow)
    statuses: list[int] = []
    with client_for(built_dir) as client:  # 모든 요청이 한 이벤트 루프를 쓴다
        worker = threading.Thread(
            target=lambda: statuses.append(client.post(URL, json=_request()).status_code)
        )
        worker.start()
        try:
            assert started.wait(timeout=30)
            health = client.get("/api/v1/health")
            cell = client.get(f"/api/v1/cells/{support.cell_id(1, 1)}")
            assert (health.status_code, cell.status_code) == (200, 200)
            assert statuses == []
        finally:
            release.set()
            worker.join(timeout=30)

    assert statuses == [200]


def test_an_unexpected_error_does_not_log_the_zone(
    built: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def explode(request: Any, *_: Any) -> None:
        raise RuntimeError(f"{request.name} {request.geometry.coordinates}")

    monkeypatch.setattr(zones, "analyze_zone", explode)

    with caplog.at_level(logging.DEBUG):
        response = built.post(URL, json=_request(name=PRIVATE_NAME))

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    logged = "\n".join(caplog.text.splitlines())
    assert "RuntimeError" in logged
    assert PRIVATE_NAME not in logged
    assert "129." not in logged
    assert PRIVATE_NAME not in response.text

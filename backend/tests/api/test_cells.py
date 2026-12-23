"""격자 상세 `GET /api/v1/cells/...` (docs/API.md 4장). 모든 값은 시험용 인공 값이다.

기본 시험 자료의 (1,1) 격자(번호 9)는 표고 73.3m, 경사 6.4°, 주변 저지대와의 높이 차 29.9m,
하천 거리 393m이고 유형 점수는 고분 25.3, 불교 78.3, 성곽 12.9, 생활 48.1이다.
"""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import box

from tests.api.support import assert_same_shape, client_for, strict_json
from tests.store import support
from tests.support import error_envelope
from tests.zone.support import api_json_blocks

OUTSIDE = error_envelope("outside_study_area", "선택한 위치는 경주시 분석 범위 밖입니다.")
WATER = error_envelope("water_cell", "수면으로 분류되어 분석하지 않은 위치입니다.")
NOT_FOUND = error_envelope("cell_not_found", "요청한 격자를 찾을 수 없습니다.")
FAR_MESSAGE = (
    "3km 안에 지정유산이 없습니다. 위험도는 알려진 유산과의 거리를 함께 반영하므로 이런 곳에서는 "
    "낮게 나올 수 있습니다. 유산이 없다는 뜻이 아니며, 환경 유사도를 함께 확인하세요."
)
E, N = support.BASE_E, support.BASE_N


def _get(client: TestClient, url: str, **params: Any) -> dict[str, Any]:
    response = client.get(url, params=params or None)
    assert response.status_code == 200, response.text
    body = strict_json(response.text)
    assert isinstance(body, dict)
    return body


def _cell(client: TestClient, col: int = 1, row: int = 1) -> dict[str, Any]:
    return _get(client, f"/api/v1/cells/{support.cell_id(col, row)}")


def _world_client(tmp_path: Path, **options: Any) -> TestClient:
    support.build_world(tmp_path, support.World(**options))
    return client_for(tmp_path)


def _type(body: dict[str, Any], key: str) -> dict[str, Any]:
    return next(item for item in body["types"] if item["key"] == key)


def _component(body: dict[str, Any], kind: str, key: str) -> dict[str, Any]:
    return next(item for item in _type(body, kind)["components"] if item["key"] == key)


def test_the_response_has_the_documented_keys(built: TestClient) -> None:
    example = api_json_blocks(4)[0]
    example["analysis"] = api_json_blocks(3)[0]["analysis"]
    example["warnings"] = []  # 아래 시험에서 따로 확인한다
    example_type = example["types"].pop()
    example["types"] = []
    components = {item["key"]: item for item in example_type.pop("components")}

    body = _cell(built)

    types = body["types"]
    body["types"] = []
    assert_same_shape(example, body)
    seen: set[str] = set()
    for item in types:
        parts = item.pop("components")
        assert_same_shape(example_type, item)
        for part in parts:
            assert_same_shape(components[part["key"]], part, f"components.{part['key']}")
            seen.add(part["key"])
    assert seen == {"environment", "proximity", "rule"}


def test_a_position_and_an_id_give_the_same_answer(built: TestClient) -> None:
    lon, lat = support.lonlat(E + 101, N + 199)

    by_position = _get(built, "/api/v1/cells/at", lon=lon, lat=lat)

    assert by_position == _cell(built)


def test_identity_analysis_and_geometry(built: TestClient) -> None:
    body = _cell(built)

    assert body["cell_id"] == support.cell_id(1, 1)
    assert body["analysis"]["analysis_id"] == support.DEFAULT_ID
    lon, lat = support.lonlat(E + 150, N + 150)
    assert body["center"] == {"lon": round(lon, 6), "lat": round(lat, 6)}
    corners = [(100, 100), (200, 100), (200, 200), (100, 200), (100, 100)]
    expected = [[round(v, 6) for v in support.lonlat(E + x, N + y)] for x, y in corners]
    assert body["polygon"] == {"type": "Polygon", "coordinates": [expected]}


def test_three_values_stay_separate(built: TestClient) -> None:
    body = _cell(built)

    assert body["risk"] == {
        "score": 22.1,
        "level": 1,
        "label": "매우 낮음",
        "dominant_type": "buddhist",
    }
    assert body["environment"] == {"score": 24.2, "level": 1, "label": "매우 낮음"}
    assert body["confidence"]["score"] == 61.5
    assert (body["confidence"]["level"], body["confidence"]["label"]) == (4, "높음")
    assert body["uncertainty"] == {"score": 7.4, "level": 2, "label": "낮음"}


def test_the_six_deductions(built: TestClient) -> None:
    deductions = _cell(built)["confidence"]["deductions"]

    assert [(d["key"], d["points"], d["scope"]) for d in deductions] == [
        ("survey_history", 15.0, "city"),
        ("geology", 10.0, "city"),
        ("history_map", 5.0, "city"),
        ("tree", 3.0, "cell"),
        ("built", 3.2, "cell"),
        ("distance", 2.3, "cell"),
    ]
    assert deductions[0]["label"] == "지표·발굴조사 이력 자료가 없다"


def test_deductions_add_up_exactly_to_the_missing_confidence(built: TestClient) -> None:
    for col, row in support.World().cells():
        confidence = _cell(built, col, row)["confidence"]
        total = sum(round(d["points"] * 10) for d in confidence["deductions"])

        assert total == 1000 - round(confidence["score"] * 10)


def test_types_are_sorted_by_score(built: TestClient) -> None:
    types = _cell(built)["types"]

    assert [(t["key"], t["score"], t["level"]) for t in types] == [
        ("buddhist", 78.3, 3),
        ("living", 48.1, 2),
        ("tomb", 25.3, 1),
        ("fortress", 12.9, 1),
    ]
    assert [t["label"] for t in types] == ["보통", "낮음", "매우 낮음", "매우 낮음"]
    assert [t["name"] for t in types] == ["불교유산", "생활·생산·기타", "고분·묘", "성곽·관아"]
    assert [t["site_count"] for t in types] == [94, 83, 43, 12]
    assert [t["small_sample"] for t in types] == [False, False, False, True]


def test_unused_components_are_left_out(built: TestClient) -> None:
    body = _cell(built)

    keys = {t["key"]: [c["key"] for c in t["components"]] for t in body["types"]}
    assert keys == {
        "tomb": ["environment", "proximity"],
        "buddhist": ["environment", "proximity"],
        "fortress": ["proximity"],
        "living": ["environment", "proximity", "rule"],
    }


def test_environment_factors_use_the_bin_of_the_cell(built: TestClient) -> None:
    factors = _component(_cell(built), "buddhist", "environment")["factors"]

    assert [(f["feature"], f["value"], f["range_min"], f["range_max"]) for f in factors] == [
        ("elevation_m", 73.3, 50.0, 80.0),
        ("slope_deg", 6.4, 6.0, 10.0),
        ("relief_500m", 29.9, 15.0, 30.0),
        ("dist_water_m", 393.0, 200.0, 400.0),
    ]
    assert factors[0]["name"] == "표고"
    assert factors[0]["unit"] == "m"
    # 시험 자료: area = 3 + 10·피처 + 구간 + 0.24, site = 4 + 20·유형 + 5·피처 + 구간 + 0.56
    assert (factors[0]["area_percent"], factors[0]["site_percent"]) == (4.2, 25.6)
    assert (factors[3]["area_percent"], factors[3]["site_percent"]) == (35.2, 41.6)


def test_proximity_reports_the_distance_to_that_type(built: TestClient) -> None:
    body = _cell(built)

    assert _component(body, "fortress", "proximity") == {
        "key": "proximity",
        "name": "근접도",
        "score": 37.7,  # 33 + 2 + 0.3·9 = 37.7
        "nearest_site_m": 309.0,
        "decay_m": 2000.0,
    }
    assert _component(body, "tomb", "proximity")["nearest_site_m"] == 109.0


def test_the_rule_grades_and_its_source(built: TestClient) -> None:
    rule = _component(_cell(built), "living", "rule")

    assert rule["name"] == "입지 규칙"
    assert rule["score"] == 60.7  # 55 + 3 + 0.3·9 = 60.7
    assert [(g["feature"], g["value"], g["grade"]) for g in rule["grades"]] == [
        ("elevation_m", 73.3, 4),
        ("slope_deg", 6.4, 5),
        ("dist_water_m", 393.0, 3),
    ]
    assert rule["source"] == {"title": "시험용 연구", "url": "https://example.invalid/rule.pdf"}


def test_a_value_on_a_boundary_belongs_to_the_upper_bin(tmp_path: Path) -> None:
    client = _world_client(tmp_path, overrides={(1, 1): {"elevation_m": 80.0}})

    body = _cell(client)

    factor = _component(body, "tomb", "environment")["factors"][0]
    assert (factor["value"], factor["range_min"], factor["range_max"]) == (80.0, 80.0, 120.0)
    assert _component(body, "living", "rule")["grades"][0]["grade"] == 3  # 77 ≤ 80 < 126


def test_terrain_and_missing_inputs_and_sources(built: TestClient) -> None:
    body = _cell(built)

    assert body["terrain"] == [
        {"key": k, "name": n, "value": v, "unit": u, "source_id": s}
        for k, n, v, u, s in (
            ("elevation_m", "표고", 73.3, "m", "cop_dem_glo30"),
            ("slope_deg", "경사", 6.4, "°", "cop_dem_glo30"),
            ("relief_500m", "주변 저지대와의 높이 차", 29.9, "m", "cop_dem_glo30"),
            ("dist_water_m", "하천 거리", 393.0, "m", "osm_gyeongju"),
        )
    ]
    assert body["missing_inputs"] == [
        {"key": "geology", "name": "지질"},
        {"key": "soil", "name": "토양"},
    ]
    assert body["limitations"] == list(support.LIMITATIONS)
    assert body["source_ids"] == list(support.SOURCE_IDS)


def test_heritage_around_the_cell(built: TestClient) -> None:
    heritage = _cell(built)["heritage"]

    site = {
        "code": "S1",
        "name": "시험용 사적 1",
        "designation": "사적",
        "zone": "designated",
        "type": "tomb",
        "era": "시험 시대",
    }
    assert heritage["overlaps"] == [site, {**site, "zone": "protection"}]
    assert heritage["nearest"] == {**site, "distance_m": 0.0}
    assert _cell(built)["warnings"] == []


def test_natural_heritage_has_no_type(built: TestClient) -> None:
    nearest = _cell(built, 6, 5)["heritage"]["nearest"]

    assert (nearest["code"], nearest["type"], nearest["era"]) == ("S3", None, None)


@pytest.mark.parametrize(("distance", "warned"), [(2999, False), (3000, False), (3001, True)])
def test_far_from_known_sites_starts_above_3_km(
    tmp_path: Path, distance: int, warned: bool
) -> None:
    west = E + 50 + distance  # (0,0) 격자 중심에서 동쪽으로 distance m
    site = support.Site("S9", "시험용 사적 9", box(west, N + 40, west + 20, N + 60))
    client = _world_client(tmp_path, sites=[site])

    body = _cell(client, 0, 0)

    assert body["heritage"]["nearest"]["distance_m"] == float(distance)
    expected = [{"code": "far_from_known_sites", "message": FAR_MESSAGE}] if warned else []
    assert body["warnings"] == expected


def test_no_heritage_anywhere_is_also_far(tmp_path: Path) -> None:
    client = _world_client(tmp_path, sites=[])

    body = _cell(client)

    assert body["heritage"] == {"overlaps": [], "nearest": None}
    assert [w["code"] for w in body["warnings"]] == ["far_from_known_sites"]


@pytest.mark.parametrize(
    ("score", "shown", "level"),
    [
        (84.96, 84.9, 3),
        (85.0, 85.0, 4),
        (float(np.float32(34.999996)), 34.9, 1),
        (35.0, 35.0, 2),
        (100.0, 100.0, 5),
    ],
)
def test_scores_are_cut_not_rounded(tmp_path: Path, score: float, shown: float, level: int) -> None:
    scores = {"tomb": score, "buddhist": 1.0, "fortress": 1.0, "living": 1.0}
    client = _world_client(tmp_path, overrides={(1, 1): {"risk_score": score, "score": scores}})

    body = _cell(client)

    assert (body["risk"]["score"], body["risk"]["level"]) == (shown, level)
    first = body["types"][0]
    assert (first["key"], first["score"], first["level"]) == ("tomb", shown, level)


def test_equal_type_scores_keep_the_type_order(tmp_path: Path) -> None:
    scores = dict.fromkeys(support.TYPES, 50.0)
    client = _world_client(tmp_path, overrides={(1, 1): {"score": scores}})

    body = _cell(client)

    assert [t["key"] for t in body["types"]] == list(support.TYPES)
    assert body["risk"]["dominant_type"] == "tomb"


@pytest.mark.parametrize("col", [8, 9])
def test_water_cells(built: TestClient, col: int) -> None:
    by_id = built.get(f"/api/v1/cells/{support.cell_id(col, 0)}")
    lon, lat = support.lonlat(*support.cell_center(col, 0))
    by_position = built.get("/api/v1/cells/at", params={"lon": lon, "lat": lat})

    assert (by_id.status_code, by_id.json()) == (404, WATER)
    assert (by_position.status_code, by_position.json()) == (404, WATER)


@pytest.mark.parametrize(
    ("lon", "lat"),
    [
        pytest.param(*support.lonlat(E + 5000, N + 5000), id="next-to-the-grid"),
        pytest.param(126.978, 37.5665, id="seoul"),
        pytest.param(129.2, -35.8, id="southern-hemisphere"),
        pytest.param(180.0, 90.0, id="limits"),
    ],
)
def test_positions_outside_the_analysis(built: TestClient, lon: float, lat: float) -> None:
    response = built.get("/api/v1/cells/at", params={"lon": lon, "lat": lat})

    assert (response.status_code, response.json()) == (404, OUTSIDE)


@pytest.mark.parametrize("wrong", ["100m_E1_N1", "nothing", "100m_E1155000_N1761000x", "a" * 3000])
def test_unknown_ids(built: TestClient, wrong: str) -> None:
    response = built.get(f"/api/v1/cells/{wrong}")

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


@pytest.mark.parametrize(
    "query",
    [
        "",
        "lon=129.2",
        "lat=35.8",
        "lon=abc&lat=35.8",
        "lon=129.2&lat=",
        "lon=nan&lat=35.8",
        "lon=129.2&lat=inf",
        "lon=-Infinity&lat=35.8",
        "lon=181&lat=35.8",
        "lon=129.2&lat=-91",
    ],
)
def test_bad_positions_are_validation_errors(built: TestClient, query: str) -> None:
    response = built.get(f"/api/v1/cells/at?{query}")

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert "129" not in str(body["error"]["details"])


def test_without_a_result_both_addresses_are_not_ready(empty_dir: Path) -> None:
    client = client_for(empty_dir)

    by_id = client.get(f"/api/v1/cells/{support.cell_id(1, 1)}")
    by_position = client.get("/api/v1/cells/at", params={"lon": 129.2, "lat": 35.8})

    for response in (by_id, by_position):
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "data_not_ready"


def test_a_rebuilt_result_changes_the_answer(tmp_path: Path) -> None:
    client = _world_client(tmp_path)
    assert _cell(client)["risk"]["score"] == 22.1

    support.build_world(
        tmp_path,
        support.World(analysis_id="R1-test000002", overrides={(1, 1): {"risk_score": 90.0}}),
    )
    body = _cell(client)

    assert (body["risk"]["score"], body["analysis"]["analysis_id"]) == (90.0, "R1-test000002")


def test_a_changed_file_stops_the_answers(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    path = tmp_path / "build" / "risk.parquet"
    path.write_bytes(path.read_bytes() + b"\0")

    response = client_for(tmp_path).get(f"/api/v1/cells/{support.cell_id(1, 1)}")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "data_not_ready"


def test_openapi_describes_both_addresses(built: TestClient) -> None:
    paths = built.get("/api/openapi.json").json()["paths"]

    for path in ("/api/v1/cells/at", "/api/v1/cells/{cell_id}"):
        operation = paths[path]["get"]
        assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/CellResponse"
        }
        assert "503" in operation["responses"]

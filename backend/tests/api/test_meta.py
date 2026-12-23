"""`GET /api/v1/meta` (docs/API.md 3장). 모든 값은 시험용 인공 값이다."""

import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.support import assert_same_shape, client_for, strict_json
from tests.store import support
from tests.support import error_envelope
from tests.zone.support import api_json_blocks

NOT_READY = error_envelope(
    "data_not_ready",
    "분석 데이터가 아직 없습니다. backend 폴더에서 uv run chigis fetch와 "
    "uv run chigis build를 차례로 실행하세요.",
)


def _meta(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/v1/meta")
    assert response.status_code == 200, response.text
    body = strict_json(response.text)
    assert isinstance(body, dict)
    return body


def _example() -> dict[str, Any]:
    example = api_json_blocks(3)[0]
    assert isinstance(example, dict)
    # 문서에서 null이 될 수 있다고 정한 자리
    for comparison in example["validation"]["comparisons"]:
        for captured in comparison["captured"]:
            captured["low"] = captured["high"] = None  # random은 범위가 없다
    example["sources"][0]["attribution"] = []  # 카탈로그에 없으면 빈 목록
    example["sources"][0]["retrieved_at"] = None  # 수집 기록이 없으면 null
    example["model_comparison"] = None  # 모델 비교를 실행하지 않았으면 null(있을 때는 따로 시험)
    return example


def test_the_response_has_the_documented_keys(built: TestClient) -> None:
    assert_same_shape(_example(), _meta(built))


def test_analysis_area_and_grid_come_from_the_result(built: TestClient) -> None:
    body = _meta(built)

    assert body["analysis"] == {
        "analysis_id": support.DEFAULT_ID,
        "created_at": "2026-12-22T00:00:00Z",
        "model_version": "risk-1.0",
        "feature_set_version": "features-1.0",
        "data_status": "simulated",
    }
    cells = len(support.World().cells())
    assert body["study_area"] == {
        "name": "시험용 범위",
        "bounds": [129.2, 35.82, 129.24, 35.86],
        "land_area_m2": cells * 10_000,
    }
    assert body["grid"] == {"cell_size_m": 100, "crs": "EPSG:5179", "cell_count": cells}


def _tile_url(name: str) -> str:
    """주소의 v는 그 파일 내용의 SHA-256 앞 12자리다."""
    return f"/tiles/{name}?v={hashlib.sha256(support.tile_content(name)).hexdigest()[:12]}"


def test_layer_addresses_carry_the_file_hash(built: TestClient) -> None:
    layers = _meta(built)["layers"]

    assert layers["grid"] == {"url": _tile_url("grid.pmtiles"), "min_zoom": 8, "max_zoom": 13}
    assert {key: value["url"] for key, value in layers.items() if key != "grid"} == {
        key: _tile_url(f"{key}.geojson")
        for key in ("boundary", "excluded", "waterways", "heritage", "heritage_points")
    }
    for layer in layers.values():
        assert built.get(layer["url"]).status_code == 200


def test_three_separate_metrics_with_five_classes(built: TestClient) -> None:
    metrics = _meta(built)["metrics"]

    assert [metric["key"] for metric in metrics] == ["risk", "confidence", "uncertainty"]
    for metric in metrics:
        assert [c["level"] for c in metric["classes"]] == [1, 2, 3, 4, 5]
        assert metric["classes"][-1]["max"] == 100
    assert metrics[2]["classes"][0] == {"level": 1, "label": "매우 낮음", "min": 0, "max": 5}
    assert all(metric["key"] != "environment" for metric in metrics)


def test_heritage_types_list_their_components(built: TestClient) -> None:
    types = _meta(built)["heritage_types"]

    assert [t["key"] for t in types] == ["tomb", "buddhist", "fortress", "living"]
    assert types[2] == {
        "key": "fortress",
        "name": "성곽·관아",
        "site_count": 12,
        "weight": 0.25,
        "components": ["proximity"],
        "small_sample": True,
    }
    assert types[3]["components"] == ["environment", "proximity", "rule"]


def test_validation_is_copied_without_undocumented_keys(built: TestClient) -> None:
    validation = _meta(built)["validation"]
    document = support.validation_document(support.World())

    assert list(validation) == [
        "method",
        "site_count",
        "block_count",
        "buffer_m",
        "interval_percent",
        "captured",
        "comparisons",
        "by_distance",
        "by_year",
        "findings",
        "caveats",
    ]
    assert validation["captured"] == document["captured"]
    assert [c["area_percent"] for c in validation["captured"]] == [5, 15, 35, 65]
    assert validation["comparisons"] == document["comparisons"]
    assert validation["comparisons"][0]["captured"][0]["low"] is None
    assert [d["buffer_m"] for d in validation["by_distance"]] == [0, 1000, 2000, 3000, 5000]
    assert "sites_left_min" not in validation["by_distance"][0]
    assert [y["known_until"] for y in validation["by_year"]] == [1975, 1985, 1995, 2005]
    year = validation["by_year"][1]
    assert list(year["later"]) == ["site_count", "full", "proximity_only", "environment_only"]
    assert list(year["later_apart"]) == [
        "min_distance_m",
        "site_count",
        "full",
        "proximity_only",
        "environment_only",
    ]
    assert year["later"]["full"] == document["by_year"][1]["later"]["full"]
    assert validation["findings"] == ["시험용 해석 문장"]
    assert validation["caveats"] == ["시험용 주의 문장"]


def test_limitations_and_sources(built: TestClient) -> None:
    body = _meta(built)

    assert body["limitations"] == list(support.LIMITATIONS)
    sources = body["sources"]
    assert [s["dataset_id"] for s in sources] == list(support.RETRIEVED)
    assert sources[0] == {
        "dataset_id": "khs_designated_boundary",
        "title": "시험용 경계",
        "attribution": ["출처: 시험용 기관"],
        "retrieved_at": "2026-12-20T07:03:49Z",
    }
    assert sources[3] == {
        "dataset_id": "cop_dem_glo30",
        "title": "cop_dem_glo30",
        "attribution": [],
        "retrieved_at": None,
    }


def test_a_result_built_without_validation_reports_null(tmp_path: Path) -> None:
    support.build_world(tmp_path, support.World(validate=False))

    body = _meta(client_for(tmp_path))

    assert body["validation"] is None


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_a_listed_validation_that_is_missing_or_changed_is_not_ready(
    tmp_path: Path, damage: str
) -> None:
    support.build_world(tmp_path)
    path = tmp_path / "build" / "validation.json"
    if damage == "missing":
        path.unlink()
    else:
        path.write_bytes(path.read_bytes().replace(b'"seed": 1', b'"seed": 2'))

    response = client_for(tmp_path).get("/api/v1/meta")

    assert (response.status_code, response.json()) == (503, NOT_READY)


def test_without_a_result_it_is_not_ready_and_health_still_works(empty_dir: Path) -> None:
    client = client_for(empty_dir)

    response = client.get("/api/v1/meta")
    health = client.get("/api/v1/health")

    assert (response.status_code, response.json()) == (503, NOT_READY)
    assert health.status_code == 200
    assert health.json()["data_ready"] is False


def test_an_unreadable_catalog_is_an_error_for_meta_only(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    (tmp_path / "catalog" / "datasets.json").write_text("{", encoding="utf-8")
    client = client_for(tmp_path)

    with caplog.at_level(logging.ERROR):
        response = client.get("/api/v1/meta")

    assert response.status_code == 500
    assert response.json() == error_envelope(
        "catalog_unavailable", "데이터 카탈로그를 읽을 수 없습니다."
    )
    assert client.get(f"/api/v1/cells/{support.cell_id(1, 1)}").status_code == 200


def test_a_rebuilt_result_is_served_without_restarting(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    client = client_for(tmp_path)
    assert _meta(client)["analysis"]["analysis_id"] == support.DEFAULT_ID
    (tmp_path / "build" / "manifest.json").unlink()
    assert client.get("/api/v1/meta").status_code == 503

    support.build_world(tmp_path, support.World(analysis_id="R1-test000002"))
    body = _meta(client)

    assert body["analysis"]["analysis_id"] == "R1-test000002"
    assert body["layers"]["boundary"]["url"] == _tile_url("boundary.geojson")


def _rewrite(data_dir: Path, world: support.World, name: str, payload: Any) -> None:
    """산출물을 바꾸고 manifest도 맞춰, 해시가 아니라 내용의 문제만 남긴다."""
    content = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    (data_dir / "build" / name).write_bytes(content)
    support.write_manifest(data_dir, world)


def _refused(data_dir: Path, caplog: pytest.LogCaptureFixture) -> str:
    """meta가 503으로 답하는지 확인하고 로그를 돌려준다."""
    with caplog.at_level(logging.ERROR):
        response = client_for(data_dir).get("/api/v1/meta")
    assert (response.status_code, response.json()) == (503, NOT_READY)
    return caplog.text


def test_missing_inputs_carry_the_reason_of_the_feature_record(built: TestClient) -> None:
    missing = _meta(built)["missing_inputs"]
    cell = strict_json(built.get(f"/api/v1/cells/{support.cell_id(1, 1)}").text)

    assert missing == [
        {"key": key, "name": name, "reason": reason} for key, name, reason in support.MISSING_INPUTS
    ]
    assert [{"key": m["key"], "name": m["name"]} for m in missing] == cell["missing_inputs"]


def test_missing_inputs_keep_the_order_of_the_cell_detail(tmp_path: Path) -> None:
    world = support.build_world(tmp_path)
    record = support.read_json(tmp_path, "features.json")
    record["features"].reverse()
    _rewrite(tmp_path, world, "features.json", record)

    missing = _meta(client_for(tmp_path))["missing_inputs"]

    assert [m["key"] for m in missing] == [key for key, _, _ in support.MISSING_INPUTS]


def test_a_result_without_missing_inputs_has_an_empty_list(tmp_path: Path) -> None:
    world = support.build_world(tmp_path)
    record = support.read_json(tmp_path, "features.json")
    record["features"] = [f for f in record["features"] if f["status"] == "available"]
    model = support.read_json(tmp_path, "risk_model.json")
    model["missing_inputs"] = []
    _rewrite(tmp_path, world, "risk_model.json", model)
    _rewrite(tmp_path, world, "features.json", record)

    assert _meta(client_for(tmp_path))["missing_inputs"] == []


def _drop_last(features: list[dict[str, Any]]) -> None:
    features.pop()


def _mark_last_available(features: list[dict[str, Any]]) -> None:
    features[-1]["status"] = "available"


def _add_one(features: list[dict[str, Any]]) -> None:
    features.append({**features[-1], "name": "survey_history"})


def _repeat_last(features: list[dict[str, Any]]) -> None:
    features.append(features[-1])


@pytest.mark.parametrize("change", [_drop_last, _mark_last_available, _add_one, _repeat_last])
def test_lists_of_missing_inputs_that_disagree_are_not_ready(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    change: Callable[[list[dict[str, Any]]], None],
) -> None:
    world = support.build_world(tmp_path)
    record = support.read_json(tmp_path, "features.json")
    change(record["features"])
    _rewrite(tmp_path, world, "features.json", record)

    assert "missing_inputs와 다릅니다" in _refused(tmp_path, caplog)


def _with_last(**changes: Any) -> Callable[[dict[str, Any]], None]:
    def change(record: dict[str, Any]) -> None:
        record["features"][-1].update(changes)

    return change


def _without_reason(record: dict[str, Any]) -> None:
    del record["features"][-1]["description"]


def _without_list(record: dict[str, Any]) -> None:
    del record["features"]


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_without_list, id="no-list"),
        pytest.param(_without_reason, id="no-reason"),
        pytest.param(_with_last(description=""), id="empty-reason"),
        pytest.param(_with_last(description=None), id="null-reason"),
        pytest.param(_with_last(status="unknown"), id="unknown-status"),
    ],
)
def test_a_feature_record_in_another_format_is_not_ready(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    change: Callable[[dict[str, Any]], None],
) -> None:
    world = support.build_world(tmp_path)
    record = support.read_json(tmp_path, "features.json")
    change(record)
    _rewrite(tmp_path, world, "features.json", record)

    assert "features.json을(를) 해석하지 못했습니다" in _refused(tmp_path, caplog)


def test_a_broken_feature_record_is_not_ready(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    world = support.build_world(tmp_path)
    _rewrite(tmp_path, world, "features.json", b"{")

    assert "features.json을(를) 해석하지 못했습니다" in _refused(tmp_path, caplog)


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("missing", "산출물 파일이 없습니다"),
        ("changed", "manifest와 내용이 다른 파일"),
        ("unlisted", "manifest에 없는 산출물"),
    ],
)
def test_a_feature_record_the_manifest_does_not_confirm_is_not_ready(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, damage: str, message: str
) -> None:
    world = support.build_world(tmp_path)
    path = tmp_path / "build" / "features.json"
    if damage == "missing":
        path.unlink()
    elif damage == "changed":  # 크기는 같고 이유만 다르다
        path.write_bytes(path.read_bytes().replace("지질 자료".encode(), "지층 자료".encode()))
    else:
        names = [name for name in support.outputs_of(tmp_path) if name != "features.json"]
        support.write_manifest(tmp_path, world, names)

    log = _refused(tmp_path, caplog)

    assert message in log
    assert "features.json" in log


def test_openapi_describes_the_missing_inputs(built: TestClient) -> None:
    schemas = built.get("/api/openapi.json").json()["components"]["schemas"]

    meta = schemas["MetaResponse"]
    assert "missing_inputs" in meta["required"]
    assert meta["properties"]["missing_inputs"]["items"] == {
        "$ref": "#/components/schemas/MissingInputReasonOut"
    }
    item = schemas["MissingInputReasonOut"]
    assert item["required"] == ["key", "name", "reason"]
    assert [field["type"] for field in item["properties"].values()] == ["string"] * 3


def test_openapi_describes_the_response(built: TestClient) -> None:
    schema = built.get("/api/openapi.json").json()

    meta = schema["paths"]["/api/v1/meta"]["get"]
    assert meta["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/MetaResponse"
    }
    assert set(meta["responses"]) >= {"200", "500", "503"}
    assert json.dumps(schema).count("ValidationOut") >= 1

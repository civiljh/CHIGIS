"""요청·응답 모델의 입력 검사(docs/API.md 6장)를 확인한다."""

import copy
import json
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from pydantic_core import ErrorDetails

from chigis.errors import validation_details
from chigis.zone.models import (
    AnalysisInfo,
    ClassDefinition,
    DevelopmentConditions,
    InsideSummary,
    SurroundingsSummary,
    ZoneAnalysis,
    ZoneRequest,
)
from tests.zone.support import api_json_blocks


def _valid() -> dict[str, Any]:
    example = api_json_blocks(6)[0]
    assert isinstance(example, dict)
    return copy.deepcopy(example)


def _errors(body: dict[str, Any]) -> list[ErrorDetails]:
    with pytest.raises(ValidationError) as caught:
        ZoneRequest.model_validate(body)
    return caught.value.errors()


def _fields(body: dict[str, Any]) -> list[str]:
    return [".".join(str(part) for part in error["loc"]) for error in _errors(body)]


def test_the_request_example_in_the_api_doc_is_valid() -> None:
    request = ZoneRequest.model_validate(_valid())

    assert request.name == "검토 구역 1"
    assert request.buffer_m == 500
    assert request.geometry.type == "Polygon"
    assert request.geometry.coordinates[0][0] == (129.21, 35.83)
    assert request.conditions.development_type == "housing"
    assert request.conditions.floors_above == 15
    assert request.conditions.excavation_depth_m == 8


def test_buffer_defaults_to_500_when_left_out() -> None:
    body = _valid()
    del body["buffer_m"]

    assert ZoneRequest.model_validate(body).buffer_m == 500


@pytest.mark.parametrize("name", ["가", "구역 1", "가" * 50])
def test_names_of_one_to_fifty_characters_are_valid(name: str) -> None:
    body = _valid()
    body["name"] = name

    assert ZoneRequest.model_validate(body).name == name


@pytest.mark.parametrize("name", ["", "가" * 51])
def test_names_outside_one_to_fifty_characters_are_rejected(name: str) -> None:
    body = _valid()
    body["name"] = name

    assert _fields(body) == ["name"]


@pytest.mark.parametrize("kind", ["MultiPolygon", "Point", "polygon", None])
def test_only_polygon_geometry_is_accepted(kind: str | None) -> None:
    body = _valid()
    body["geometry"]["type"] = kind

    assert _fields(body) == ["geometry.type"]


def test_a_missing_geometry_or_coordinates_is_rejected() -> None:
    body = _valid()
    del body["geometry"]["coordinates"]
    assert _fields(body) == ["geometry.coordinates"]

    body = _valid()
    del body["geometry"]
    assert _fields(body) == ["geometry"]

    body = _valid()
    body["geometry"]["coordinates"] = []
    assert _fields(body) == ["geometry.coordinates"]


@pytest.mark.parametrize("position", [[129.21], [129.21, 35.83, 12.0], [], "129.21,35.83"])
def test_a_position_is_exactly_longitude_and_latitude(position: Any) -> None:
    body = _valid()
    body["geometry"]["coordinates"][0][1] = position

    assert _errors(body)
    assert all(field.startswith("geometry.coordinates.0.1") for field in _fields(body))


@pytest.mark.parametrize(
    ("lon", "lat"),
    [
        (180.001, 35.83),
        (-180.001, 35.83),
        (129.21, 90.001),
        (129.21, -90.001),
        # 경도와 위도를 바꿔 보낸 경우: 위도 자리에 129가 들어간다
        (35.83, 129.21),
        (3000.0, 35.83),
    ],
)
def test_coordinates_outside_the_lonlat_range_are_rejected(lon: float, lat: float) -> None:
    body = _valid()
    body["geometry"]["coordinates"][0][2] = [lon, lat]

    assert _errors(body)
    assert all(field.startswith("geometry.coordinates.0.2") for field in _fields(body))


@pytest.mark.parametrize(("lon", "lat"), [(180.0, 90.0), (-180.0, -90.0), (0.0, 0.0)])
def test_the_range_limits_are_inclusive(lon: float, lat: float) -> None:
    body = _valid()
    body["geometry"]["coordinates"][0][2] = [lon, lat]

    ZoneRequest.model_validate(body)


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_numbers_are_rejected_even_though_json_loads_accepts_them(token: str) -> None:
    # json.loads는 NaN과 Infinity를 읽는다. 위도 한계(le=90)만으로는 Infinity가 막히지 않는다.
    body = json.loads(json.dumps(_valid()).replace("35.84", token, 1))

    assert _errors(body)


def test_unknown_keys_are_rejected_instead_of_ignored() -> None:
    body = _valid()
    body["buffer"] = 300  # buffer_m의 오타
    assert _fields(body) == ["buffer"]

    body = _valid()
    body["geometry"]["srid"] = 4326
    assert _fields(body) == ["geometry.srid"]

    body = _valid()
    body["conditions"]["floors"] = 3
    assert _fields(body) == ["conditions.floors"]


@pytest.mark.parametrize("value", [100, 500, 1000, 500.0])
def test_buffer_of_100_to_1000_metres_is_valid(value: float) -> None:
    body = _valid()
    body["buffer_m"] = value

    assert ZoneRequest.model_validate(body).buffer_m == int(value)


@pytest.mark.parametrize("value", [0, 99, 1001, -500, 500.5, "abc", None])
def test_buffer_outside_100_to_1000_or_not_an_integer_is_rejected(value: Any) -> None:
    body = _valid()
    body["buffer_m"] = value

    assert _fields(body) == ["buffer_m"]


def test_development_type_is_required_and_limited_to_the_documented_values() -> None:
    for kind in ("housing", "commercial", "industrial", "road", "public", "energy", "other"):
        body = _valid()
        body["conditions"]["development_type"] = kind
        assert ZoneRequest.model_validate(body).conditions.development_type == kind

    body = _valid()
    body["conditions"]["development_type"] = "park"
    assert _fields(body) == ["conditions.development_type"]

    body = _valid()
    del body["conditions"]["development_type"]
    assert _fields(body) == ["conditions.development_type"]

    body = _valid()
    del body["conditions"]
    assert _fields(body) == ["conditions"]


def test_every_condition_except_the_type_may_be_left_out_or_null() -> None:
    only_type = DevelopmentConditions.model_validate({"development_type": "road"})
    assert only_type.model_dump() == {
        "development_type": "road",
        "building_area_m2": None,
        "infrastructure_area_m2": None,
        "floors_above": None,
        "floors_below": None,
        "excavation_depth_m": None,
    }

    nulls = {
        "development_type": "road",
        "building_area_m2": None,
        "infrastructure_area_m2": None,
        "floors_above": None,
        "floors_below": None,
        "excavation_depth_m": None,
    }
    assert DevelopmentConditions.model_validate(nulls) == only_type


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("building_area_m2", 0),
        ("building_area_m2", 100_000_000),
        ("infrastructure_area_m2", 0.5),
        ("infrastructure_area_m2", 100_000_000.0),
        ("excavation_depth_m", 0),
        ("excavation_depth_m", 1000),
        ("floors_above", 0),
        ("floors_above", 200),
        ("floors_below", 200),
        ("floors_below", 3.0),
    ],
)
def test_condition_values_at_the_limits_are_valid(field: str, value: float) -> None:
    conditions = DevelopmentConditions.model_validate({"development_type": "housing", field: value})

    assert getattr(conditions, field) == value


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("building_area_m2", -0.1),
        ("building_area_m2", 100_000_000.1),
        ("infrastructure_area_m2", -1),
        ("infrastructure_area_m2", 100_000_001),
        ("excavation_depth_m", -0.1),
        ("excavation_depth_m", 1000.1),
        ("floors_above", -1),
        ("floors_above", 201),
        ("floors_above", 3.5),
        ("floors_below", -1),
        ("floors_below", 201),
        ("floors_below", 2.5),
        ("building_area_m2", "abc"),
        ("excavation_depth_m", [8]),
    ],
)
def test_condition_values_outside_the_limits_are_rejected(field: str, value: Any) -> None:
    body = _valid()
    body["conditions"][field] = value

    assert _fields(body) == [f"conditions.{field}"]


@pytest.mark.parametrize(
    "field", ["building_area_m2", "infrastructure_area_m2", "excavation_depth_m"]
)
@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_conditions_are_rejected(field: str, token: str) -> None:
    body = _valid()
    body["conditions"][field] = json.loads(f"[{token}]")[0]

    assert _fields(body) == [f"conditions.{field}"]


def test_validation_details_name_the_field_in_korean_without_echoing_values() -> None:
    body = _valid()
    body["geometry"]["coordinates"][0][2] = [35.83, 129.2112]
    body["conditions"]["building_area_m2"] = -777
    with pytest.raises(ValidationError) as caught:
        ZoneRequest.model_validate(body)

    details = validation_details(RequestValidationError(caught.value.errors()))

    assert details == [
        {"field": "geometry.coordinates.0.2.1", "reason": "허용 범위를 벗어났습니다."},
        {"field": "conditions.building_area_m2", "reason": "허용 범위를 벗어났습니다."},
    ]
    assert "129.2112" not in json.dumps(details)
    assert "777" not in json.dumps(details)


def test_requests_are_immutable() -> None:
    request = ZoneRequest.model_validate(_valid())

    with pytest.raises(ValidationError):
        request.name = "다른 이름"  # type: ignore[misc]


def test_class_definitions_need_a_level_from_one_to_five() -> None:
    ClassDefinition(level=1, label="매우 낮음", min=0, max=35)
    ClassDefinition(level=5, label="매우 높음", min=95, max=100)
    for level in (0, 6):
        with pytest.raises(ValidationError):
            ClassDefinition(level=level, label="x", min=0, max=1)


def test_analysis_info_needs_a_timezone_and_a_known_data_status() -> None:
    AnalysisInfo(
        analysis_id="R1-0a1b2c3d4e",
        created_at=datetime(2026, 12, 20, 3, 0, tzinfo=UTC),
        model_version="risk-1.0",
        feature_set_version="features-1.0",
        data_status="experimental",
    )
    with pytest.raises(ValidationError):
        AnalysisInfo(
            analysis_id="R1-0a1b2c3d4e",
            created_at=datetime(2026, 12, 20, 3, 0),  # 시간대 없는 값을 일부러 쓴다
            model_version="risk-1.0",
            feature_set_version="features-1.0",
            data_status="experimental",
        )
    with pytest.raises(ValidationError):
        AnalysisInfo(
            analysis_id="R1-0a1b2c3d4e",
            created_at=datetime(2026, 12, 20, 3, 0, tzinfo=UTC),
            model_version="risk-1.0",
            feature_set_version="features-1.0",
            data_status="fake",  # type: ignore[arg-type]
        )


def test_the_openapi_schemas_can_be_generated() -> None:
    # API-001이 이 모델을 그대로 FastAPI 경로에 쓴다.
    assert "geometry" in ZoneRequest.model_json_schema()["properties"]
    assert "surroundings" in ZoneAnalysis.model_json_schema()["properties"]


def test_inside_and_surroundings_have_the_keys_of_the_api_doc_in_order() -> None:
    example = api_json_blocks(6)[1]

    assert list(InsideSummary.model_fields) == list(example["inside"])
    assert list(SurroundingsSummary.model_fields) == list(example["surroundings"])


def test_the_environment_summary_has_no_max_cell_id() -> None:
    example = api_json_blocks(6)[1]["inside"]["environment"]
    annotation = InsideSummary.model_fields["environment"].annotation

    assert annotation is not None
    assert list(annotation.model_fields) == list(example) == ["mean", "max", "classes"]

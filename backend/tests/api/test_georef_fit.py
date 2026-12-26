"""`POST /api/v1/georef/fit`: 고친 기준점으로 다시 계산한다. 결과 파일 없이도 되고 저장하지 않는다.

점은 실제 도엽의 도곽 정의로 만든 시험용 값이다(지도 그림은 쓰지 않는다).
"""

import json
import logging
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from numpy.typing import NDArray

from chigis.api import georef as georef_api
from chigis.geo.crs import analysis_to_lonlat_array
from chigis.georef import corners
from chigis.georef.control import ControlPoints, control_points
from chigis.georef.evaluate import cross_validate, sheet_stats
from chigis.georef.match import Window, window_origins
from chigis.georef.settings import SETTINGS
from chigis.georef.transforms import TRANSFORMS
from chigis.histmap.sheets import SHEETS
from tests.api.support import client_for, strict_json

URL = "/api/v1/georef/fit"
SHEET = SHEETS[0]
FloatArray = NDArray[np.float64]


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return client_for(tmp_path / "data")


def lonlat_of(ground: FloatArray) -> FloatArray:
    lon, lat = analysis_to_lonlat_array(ground[:, 0], ground[:, 1])
    return np.round(np.column_stack([lon, lat]), 7)


def lattice() -> ControlPoints:
    """실제 창 자리(400화소 간격)의 기준점. 맞춘 자리는 부드럽게 휜 만큼 옮긴다."""
    windows = []
    for row, col, x0, y0 in window_origins(SHEET, SETTINGS):
        half = (SETTINGS.scale * SETTINGS.window - 1) / 2
        x, y = SETTINGS.scale * x0 + half, SETTINGS.scale * y0 + half
        dx = 8 + 0.0005 * (x - 5000) + 2 * math.sin(y / 1500)
        dy = -5 + 2 * math.cos(x / 1700)
        windows.append(Window(row, col, x, y, dx, dy, peak=1.0, second=0.1, contrast=10.0))
    return control_points(SHEET, 1, windows, SETTINGS)


def at_pixels(pixels: FloatArray, shift: FloatArray | tuple[float, float]) -> list[dict[str, Any]]:
    """화소 자리의 지금 방식 경위도(old)와 `shift`(m)만큼 옮긴 맞춘 자리(target)."""
    old = np.round(corners.to_lonlat(SHEET, pixels), 7)
    target = lonlat_of(corners.to_ground(SHEET, pixels) + shift)
    return [{"old": list(a), "target": list(b)} for a, b in zip(old, target, strict=True)]


def spread_pixels(count: int) -> FloatArray:
    """도곽 안에 고르게 흩은 화소."""
    rng = np.random.default_rng(3)
    u = rng.uniform(0.05, 0.95, count)
    v = rng.uniform(0.05, 0.95, count)
    x = SHEET.top_left[0] + u * (SHEET.top_right[0] - SHEET.top_left[0])
    y = SHEET.top_left[1] + v * (SHEET.bottom_left[1] - SHEET.top_left[1])
    return np.column_stack([x, y])


def post(
    client: TestClient, points: list[dict[str, Any]], transform: str = "affine", sheet: str = ""
) -> Any:
    body = {"sheet": sheet or SHEET.sheet_id, "transform": transform, "points": points}
    return client.post(URL, json=body)


def test_sending_the_automatic_points_back_gives_the_same_table(client: TestClient) -> None:
    points = lattice()
    used = points.used
    assert used.sum() > 150
    pixels = points.pixels[used]
    current = corners.to_ground(SHEET, pixels)
    target = corners.ground_of_lonlat(points.target[used])
    validation = cross_validate(pixels, current, target, SETTINGS)
    request = [
        {"old": list(old), "target": list(new)}
        for old, new in zip(points.old[used], points.target[used], strict=True)
    ]

    response = post(client, request, transform="poly2")

    assert response.status_code == 200
    body = strict_json(response.text)
    assert [p["pixel"] for p in body["points"]] == pixels.tolist()
    assert [t["id"] for t in body["transforms"]] == list(TRANSFORMS)
    for entry in body["transforms"]:
        expected = sheet_stats(validation, entry["id"])
        if expected is None:
            assert entry["cv"] is None, entry
            continue
        assert entry["usable"] is True
        assert entry["cv"]["points"] == expected.points
        for key in ("median_m", "p90_m", "rmse_m"):
            assert entry["cv"][key] == pytest.approx(getattr(expected, key), abs=0.2), entry
    residuals = validation.residuals["poly2"]
    for point, residual in zip(body["points"], residuals, strict=True):
        if np.isnan(residual).any():
            assert point["residual"] is None
        else:
            assert point["residual"] == pytest.approx(residual.tolist(), abs=0.2)


def affine_ground(pixels: FloatArray) -> FloatArray:
    """화소의 아핀 식인 맞춘 자리(m): 지금 방식에 가깝고 (40, −25)m와 약한 비틀림을 더했다."""
    center = np.array([5000.0, 3600.0])
    linear = corners.affine_of(SHEET) @ np.array([[1.002, 0.001], [-0.001, 0.999]])
    base = corners.to_ground(SHEET, center[None])[0] + np.array([40.0, -25.0])
    return np.asarray(base + (pixels - center) @ linear.T, dtype=np.float64)


def test_points_that_are_an_affine_warp_are_recovered(client: TestClient) -> None:
    pixels = np.round(spread_pixels(60), 1)
    warp = affine_ground(pixels) - corners.to_ground(SHEET, pixels)

    response = post(client, at_pixels(pixels, warp))

    assert response.status_code == 200
    body = strict_json(response.text)
    by_id = {t["id"]: t for t in body["transforms"]}
    assert all(t["usable"] and t["reason"] is None for t in body["transforms"])
    assert by_id["affine"]["cv"]["median_m"] < 0.5
    assert by_id["corners"]["cv"]["median_m"] > 30
    assert by_id[body["best"]]["cv"]["median_m"] < 1
    assert all(p["residual"] is not None and p["fitted"] is not None for p in body["points"])
    assert max(math.hypot(*p["fitted"]) for p in body["points"]) < 0.5
    assert len(body["grid"]) > 30
    moved = [row for row in body["grid"] if row["to"] is not None]
    assert moved
    for row in moved:
        end = corners.ground_of_lonlat(np.array([row["to"]]))[0]
        expected = affine_ground(corners.to_pixels(SHEET, np.array([row["from"]])))[0]
        assert np.linalg.norm(end - expected) < 1


def test_the_grid_is_left_empty_where_no_point_is_within_2km(client: TestClient) -> None:
    rng = np.random.default_rng(5)
    corner = np.array(SHEET.top_left)
    pixels = corner + rng.uniform(100, 1100, (30, 2))

    response = post(client, at_pixels(pixels, (10.0, 0.0)), transform="similarity")

    body = response.json()
    assert any(row["to"] is None for row in body["grid"])
    near = corners.to_ground(SHEET, pixels)
    for row in body["grid"]:
        start = corners.ground_of_lonlat(np.array([row["from"]]))[0]
        closest = np.linalg.norm(near - start, axis=1).min()
        assert (row["to"] is not None) == (closest <= 2000)


def test_too_few_points_say_how_many_are_needed(client: TestClient) -> None:
    response = post(client, at_pixels(spread_pixels(3), (10.0, 0.0)))

    assert response.status_code == 200
    body = response.json()
    by_id = {t["id"]: t for t in body["transforms"]}
    assert by_id["affine"]["usable"] is False
    assert by_id["affine"]["reason"] == "기준점이 6곳 이상 필요합니다(지금 3곳)."
    assert by_id["corners"]["usable"] is True
    assert all(t["cv"] is None for t in body["transforms"])
    assert body["best"] is None
    assert all(p["residual"] is None and p["fitted"] is None for p in body["points"])
    assert all(row["to"] is None for row in body["grid"])


def test_points_on_one_line_cannot_be_fitted(client: TestClient) -> None:
    start = np.array(SHEET.top_left) + 100
    end = np.array(SHEET.bottom_right) - 500
    pixels = start + (end - start) * np.linspace(0.0, 1.0, 30)[:, None]

    response = post(client, at_pixels(pixels, (10.0, 0.0)), transform="tps")

    body = response.json()
    assert response.status_code == 200
    for entry in body["transforms"]:
        if entry["id"] != "corners":
            assert (entry["usable"], entry["cv"]) == (False, None), entry
            assert entry["reason"] == "기준점이 한 줄로 놓여 있어 풀 수 없습니다."
    assert all(row["to"] is None for row in body["grid"])


def one_point(old: list[float], target: list[float]) -> list[dict[str, Any]]:
    return [{"old": old, "target": target}]


def good_point() -> list[dict[str, Any]]:
    return at_pixels(spread_pixels(1), (10.0, 0.0))


def outside_point() -> list[dict[str, Any]]:
    """도곽 서쪽 밖의 자리."""
    return at_pixels(np.array([[SHEET.top_left[0] - 60.0, 3000.0]]), (10.0, 0.0))


@pytest.mark.parametrize(
    ("points", "sheet", "code", "message"),
    [
        (good_point(), "zz000zz0000", "georef_unknown_sheet", "알 수 없는 도엽입니다."),
        (outside_point(), "", "georef_point_outside_sheet", "옛 지도 위의 자리(old)가"),
        (
            at_pixels(spread_pixels(2), np.array([[10.0, 0.0], [2100.0, 0.0]])),
            "",
            "georef_target_too_far",
            "2km보다 멉니다",
        ),
        (
            one_point([127.0, 37.5], [127.0, 37.5]),
            "",
            "georef_point_out_of_range",
            "경주 주변 범위",
        ),
    ],
)
def test_points_that_cannot_be_used_are_refused_in_korean(
    client: TestClient, points: list[dict[str, Any]], sheet: str, code: str, message: str
) -> None:
    response = post(client, points, sheet=sheet)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == code
    assert message in error["message"]
    for point in points:
        assert str(point["old"][0]) not in response.text


def test_the_point_number_of_the_problem_is_given(client: TestClient) -> None:
    points = good_point() + outside_point()

    error = post(client, points).json()["error"]

    assert error["details"] == {"point": 1}


@pytest.mark.parametrize(
    "change",
    [
        {"points": []},
        {"points": [{"old": [129.2, 35.8], "target": [129.2, 35.8]}] * 401},
        {"points": [{"old": ["abc", 35.8], "target": [129.2, 35.8]}]},
        {"points": [{"old": [129.2, 35.8]}]},
        {"points": [{"old": [129.2, 35.8], "target": [129.2, 35.8], "extra": 1}]},
        {"transform": "spline9"},
        {"sheet": "x" * 41},
    ],
)
def test_requests_that_are_not_the_right_shape_are_422(
    client: TestClient, change: dict[str, Any]
) -> None:
    body = {"sheet": SHEET.sheet_id, "transform": "affine", "points": good_point()} | change

    response = client.post(URL, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_numbers_that_are_not_numbers_are_422(client: TestClient, value: str) -> None:
    body = (
        f'{{"sheet": "{SHEET.sheet_id}", "transform": "affine", '
        f'"points": [{{"old": [{value}, 35.8], "target": [129.2, 35.8]}}]}}'
    )

    response = client.post(URL, content=body, headers={"content-type": "application/json"})

    assert response.status_code == 422
    assert strict_json(response.text)["error"]["code"] == "validation_error"


def test_no_received_position_reaches_the_logs(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    good = good_point()
    bad = one_point([127.1234567, 37.1234567], [127.1234567, 37.1234567])

    with caplog.at_level(logging.DEBUG):
        assert post(client, good, transform="corners").status_code == 200
        assert post(client, bad).status_code == 422
        assert post(client, outside_point()).status_code == 422
        assert client.post(URL, content=b'{"points": 127.1234567}').status_code == 422

    text = caplog.text + json.dumps([r.getMessage() for r in caplog.records])
    assert "127.1234567" not in text
    assert str(good[0]["old"][0]) not in text
    assert str(good[0]["target"][1]) not in text


def test_an_unexpected_error_logs_no_position(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    good = good_point()

    def fail(*args: object, **kwargs: object) -> None:
        raise ValueError(f"위치 {good[0]['old']}")

    monkeypatch.setattr(georef_api, "fit_points", fail)
    with caplog.at_level(logging.DEBUG, logger="chigis"):
        response = post(client, good)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "ValueError" in caplog.text
    assert str(good[0]["old"][0]) not in caplog.text + response.text
    assert all(record.exc_info is None for record in caplog.records)


def test_openapi_describes_the_endpoint_and_hides_the_tiles(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()

    operation = schema["paths"][URL]["post"]
    assert operation["tags"] == ["georef"]
    assert "/tiles/georef.pmtiles" not in schema["paths"]
    fields = schema["components"]["schemas"]["FitGridOut"]["properties"]
    assert list(fields) == ["from", "to"]

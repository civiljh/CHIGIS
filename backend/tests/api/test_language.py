"""`Accept-Language`와 API 전체 (ADR-0014): 한국어는 그대로, 영어에는 남은 한글이 없다.

시험용 인공 자료로 확인하며, `realdata` 시험은 실제 분석 결과로 같은 것을 확인한다.
"""

import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final, cast

import pytest
from fastapi.testclient import TestClient

from chigis.address.build import build_address
from chigis.api import zones
from chigis.api.app import create_app
from chigis.config import Settings
from chigis.i18n.middleware import LanguageMiddleware
from chigis.store import AnalysisStore
from tests.address import support as address_support
from tests.api.support import client_for, strict_json
from tests.i18n.support import SYNTHETIC_WORLD_PHRASES, untranslated, use_synthetic_english
from tests.store import support

EN: Final = {"Accept-Language": "en"}
ROUTES: Final = (
    "meta",
    "datasets",
    "history-map",
    "georef",
    "graph",
    "oldmap",
    "embedding",
    "features",
    "addresses",
    "health",
    "heritage-names",
)
ERRORS: Final[tuple[tuple[str, str, dict[str, Any] | None], ...]] = (
    ("get", "/api/v1/none", None),
    ("get", "/api/v1/cells/xx", None),
    ("get", "/api/v1/cells/at?lon=1", None),
    ("get", "/api/v1/cells/at?lon=a&lat=35", None),
    ("get", "/api/v1/cells/at?lon=999&lat=35", None),
    ("get", "/api/v1/cells/at?lon=126.9&lat=37.5", None),
    ("get", "/api/v1/addresses/search", None),
    ("post", "/api/v1/meta", {}),
    ("post", "/api/v1/zones/analyze", {}),
    ("post", "/api/v1/zones/analyze", {"name": "x", "extra": 1}),
)
_TIME: Final = re.compile(rb'"analyzed_at":"[^"]*"|"time":"[^"]*"')


def _zone_request() -> dict[str, Any]:
    west, south = support.BASE_E + 110, support.BASE_N + 110
    corners = [(0, 0), (280, 0), (280, 280), (0, 280), (0, 0)]
    ring = [list(support.lonlat(west + x, south + y)) for x, y in corners]
    return {
        "name": "시험용 검토 구역",
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "buffer_m": 500,
        "conditions": {"development_type": "road", "excavation_depth_m": 2},
    }


def _requests(client: TestClient, headers: dict[str, str]) -> Iterator[tuple[str, Any]]:
    """화면이 보내는 요청들과 그 응답."""
    for route in ROUTES:
        yield route, client.get(f"/api/v1/{route}", headers=headers)
    for col, row in ((1, 1), (2, 2), (4, 4)):
        lon, lat = support.lonlat(*support.cell_center(col, row))
        params = {"lon": lon, "lat": lat}
        yield f"cell {col},{row}", client.get("/api/v1/cells/at", params=params, headers=headers)
    for method, path, body in ERRORS:
        kwargs: dict[str, Any] = {"headers": headers} | ({"json": body} if body is not None else {})
        yield f"{method} {path}", client.request(method, path, **kwargs)
    yield "zone", client.post("/api/v1/zones/analyze", json=_zone_request(), headers=headers)


def _client_without_language(data_dir: Path) -> TestClient:
    """언어 미들웨어를 뺀 앱. 바꾸기 전의 응답과 같다."""
    settings = Settings(_env_file=None, data_dir=data_dir, frontend_dir=data_dir / "no-frontend")
    app = create_app(settings)
    app.user_middleware = [
        m for m in app.user_middleware if cast(object, m.cls) is not LanguageMiddleware
    ]
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def synthetic(monkeypatch: pytest.MonkeyPatch) -> None:
    use_synthetic_english(monkeypatch, list(SYNTHETIC_WORLD_PHRASES))


@pytest.mark.parametrize("headers", [{}, {"Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8"}])
def test_korean_answers_are_the_same_as_without_the_middleware(
    built_dir: Path, headers: dict[str, str]
) -> None:
    before = _requests(_client_without_language(built_dir), headers)
    after = _requests(client_for(built_dir), headers)

    for (name, old), (_, new) in zip(before, after, strict=True):
        assert new.status_code == old.status_code, name
        assert _TIME.sub(b"", new.content) == _TIME.sub(b"", old.content), name


@pytest.mark.usefixtures("synthetic")
def test_english_answers_have_no_korean_outside_names_and_originals(built_dir: Path) -> None:
    client = client_for(built_dir)

    for name, response in _requests(client, EN):
        body = strict_json(response.text)
        assert untranslated(body) == [], name
        assert response.headers["content-language"] == "en", name
        assert response.headers["vary"] == "Accept-Language", name


def test_english_keeps_the_shape_and_values(built_dir: Path) -> None:
    client = client_for(built_dir)
    korean = client.post("/api/v1/zones/analyze", json=_zone_request()).json()
    english = client.post("/api/v1/zones/analyze", json=_zone_request(), headers=EN).json()

    assert list(english) == list(korean)
    assert english["inside"]["risk"]["mean"] == korean["inside"]["risk"]["mean"]
    assert [c["status"] for c in english["checks"]] == [c["status"] for c in korean["checks"]]
    assert english["checks"][0]["title"] == "Area threshold for impact diagnosis"
    assert english["zone"]["name"] == "시험용 검토 구역"


@pytest.mark.parametrize(
    ("route", "status"),
    [
        ("meta", 503),
        ("datasets", 500),
        ("cells/at?lon=129.2&lat=35.8", 503),
        ("heritage-names", 503),
    ],
)
def test_without_data_the_errors_are_english(tmp_path: Path, route: str, status: int) -> None:
    client = client_for(tmp_path / "data")

    response = client.get(f"/api/v1/{route}", headers=EN)

    assert response.status_code == status, response.text
    assert untranslated(response.json()) == []
    assert response.headers["content-language"] == "en"


@pytest.mark.parametrize("path", ["/api/v1/_probe/boom", "/api/v1/zones/analyze"])
def test_an_unexpected_error_is_answered_in_the_requested_language(
    built_dir: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    def explode(*_: Any) -> None:
        raise RuntimeError("시험용 오류")

    # `_probe`의 500은 언어 미들웨어 밖에서, 구역 분석의 500은 안에서 나간다.
    monkeypatch.setattr(zones, "analyze_zone", explode)
    client = client_for(built_dir)
    method, body = ("POST", _zone_request()) if "zones" in path else ("GET", None)

    english = client.request(method, path, json=body, headers=EN)
    korean = client.request(method, path, json=body)

    assert (english.status_code, korean.status_code) == (500, 500)
    assert english.json()["error"]["message"] == "A server error occurred."
    assert korean.json()["error"]["message"] == "서버에서 오류가 발생했습니다."
    assert english.headers["content-language"] == "en"
    assert korean.headers["content-language"] == "ko"
    assert english.headers["vary"] == "Accept-Language"
    assert korean.headers["vary"] == "Accept-Language"


@pytest.fixture(scope="module")
def address_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("address") / "data"
    address_support.build_world(data_dir)
    build_address(data_dir)
    return data_dir


def test_address_search_results_are_passed_through(
    address_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client = client_for(address_dir)
    for q in ("시험로 2", "가상동", "없는 말"):
        korean = client.get("/api/v1/addresses/search", params={"q": q})
        english = client.get("/api/v1/addresses/search", params={"q": q}, headers=EN)

        assert english.status_code == 200
        assert english.content == korean.content
        assert english.headers["content-language"] == "en"
    assert "시험로" not in caplog.text


def test_the_address_summary_is_english(address_dir: Path) -> None:
    body = client_for(address_dir).get("/api/v1/addresses", headers=EN).json()

    assert body["available"] is True
    assert untranslated(body) == []


# --- 실제 자료 ----------------------------------------------------------------------------------

REPO_ROOT: Final = Path(__file__).resolve().parents[3]
DATA_DIR: Final = Path(os.environ.get("CHIGIS_DATA_DIR") or REPO_ROOT / "data")
needs_real_data = pytest.mark.skipif(
    not (DATA_DIR / "build" / "manifest.json").is_file(), reason=f"분석 결과가 없습니다: {DATA_DIR}"
)


@pytest.fixture(scope="module")
def real() -> TestClient:
    return client_for(DATA_DIR)


@pytest.fixture(scope="module")
def real_without_language() -> TestClient:
    return _client_without_language(DATA_DIR)


@pytest.mark.realdata
@needs_real_data
@pytest.mark.parametrize("route", [r for r in ROUTES if r != "oldmap"])
def test_real_answers_are_english_and_korean_stays_the_same(
    real: TestClient, real_without_language: TestClient, route: str
) -> None:
    korean = real.get(f"/api/v1/{route}")
    english = real.get(f"/api/v1/{route}", headers=EN)

    assert (korean.status_code, english.status_code) == (200, 200), english.text
    assert untranslated(english.json()) == []
    before = real_without_language.get(f"/api/v1/{route}")
    # `health`의 `time`은 요청마다 다르다.
    assert _TIME.sub(b"", korean.content) == _TIME.sub(b"", before.content)


@pytest.mark.realdata
@needs_real_data
def test_every_real_heritage_site_has_an_english_name(real: TestClient) -> None:
    codes = set(AnalysisStore(DATA_DIR).current().zone_context.heritage.code)

    assert set(real.get("/api/v1/heritage-names").json()["names"]) == codes


@pytest.mark.realdata
@needs_real_data
@pytest.mark.parametrize(
    ("lon", "lat", "status"),
    # 대릉원, 불국사 일대, 읍성 북쪽, 분석 범위(경주시) 밖
    [
        (129.2114, 35.8345, 200),
        (129.3319, 35.7902, 200),
        (129.225, 35.845, 200),
        (129.1, 35.95, 422),
    ],
)
def test_real_cells_and_zones_are_english_and_korean_stays_the_same(
    real: TestClient, real_without_language: TestClient, lon: float, lat: float, status: int
) -> None:
    cell = real.get("/api/v1/cells/at", params={"lon": lon, "lat": lat}, headers=EN)
    assert cell.status_code in (200, 404), cell.text
    assert untranslated(cell.json()) == []

    corners = [(0.0, 0.0), (0.003, 0.0), (0.003, 0.002), (0.0, 0.002), (0.0, 0.0)]
    body = {
        "name": "검토 구역",
        "geometry": {"type": "Polygon", "coordinates": [[[lon + x, lat + y] for x, y in corners]]},
        "buffer_m": 500,
        "conditions": {"development_type": "housing", "building_area_m2": 999999},
    }
    zone = real.post("/api/v1/zones/analyze", json=body, headers=EN)
    korean = real.post("/api/v1/zones/analyze", json=body)
    before = real_without_language.post("/api/v1/zones/analyze", json=body)

    assert zone.status_code == status, zone.text
    assert untranslated(zone.json()) == []
    assert _TIME.sub(b"", korean.content) == _TIME.sub(b"", before.content)

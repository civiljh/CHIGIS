"""주소 찾기 API(docs/API.md 11장). 지어낸 자료로 만든 결과를 읽는다."""

import logging
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chigis.address.build import build_address
from chigis.address.result import AddressStore
from chigis.address.texts import NOTES, OFFICIAL_NOTE
from chigis.api.privacy import ACCESS_LOGGER_NAME
from tests.address import support
from tests.api.support import client_for

SEARCH = "/api/v1/addresses/search"
SUMMARY = "/api/v1/addresses"
# 로그와 오류에 남으면 안 되는 적은 글자
TYPED = "시험로 2"


@pytest.fixture(scope="module")
def built_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = tmp_path_factory.mktemp("address") / "data"
    support.build_world(data_dir)
    build_address(data_dir)
    return data_dir


@pytest.fixture(scope="module")
def built(built_dir: Path) -> TestClient:
    return client_for(built_dir)


def search(client: TestClient, q: str, **params: object) -> dict[str, object]:
    response = client.get(SEARCH, params={"q": q, **params})
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def test_before_building_nothing_is_available(tmp_path: Path) -> None:
    client = client_for(tmp_path)

    assert search(client, TYPED) == {
        "available": False,
        "outcome": "none",
        "query": None,
        "total": 0,
        "matches": [],
        "roads": [],
    }
    assert client.get(SUMMARY).json() == {"available": False, "result": None}


def test_a_building_address_is_found(built: TestClient) -> None:
    body = search(built, "시험로 2")

    assert body == {
        "available": True,
        "outcome": "found",
        "query": {"kind": "road", "name": "시험로", "number": "2"},
        "total": 1,
        "matches": [
            {
                "id": f"{support.A}-2-0",
                "road_address": "시험로 2",
                "lot_address": "가상동 102",
                "matched_lot": None,
                "building_name": None,
                "postal_code": "00000",
                "place": {
                    "source": "building",
                    "basis": "shops",
                    "lon": support.on_a(20, 10)[0],
                    "lat": support.on_a(20, 10)[1],
                    "within_m": 100,
                    "bounds": body["matches"][0]["place"]["bounds"],  # type: ignore[index]
                    "area_name": None,
                },
            }
        ],
        "roads": [],
    }


def test_an_area_has_no_point(built: TestClient) -> None:
    body = search(built, "가상길 5")

    place = body["matches"][0]["place"]  # type: ignore[index]
    assert (place["source"], place["basis"], place["area_name"]) == ("area", "town", "가상동")
    assert (place["lon"], place["lat"], place["within_m"]) == (None, None, None)
    west, south, east, north = place["bounds"]
    assert west < east
    assert south < north


def test_names_near_numbers_and_suggestions(built: TestClient) -> None:
    named = search(built, "마을회관")
    near = search(built, "시험로 9999")
    suggested = search(built, "시험남")
    related = search(built, "가상동 900-1")

    assert named["query"] == {"kind": "building", "name": "마을회관", "number": None}
    assert named["matches"][0]["building_name"] == "시험 마을회관"  # type: ignore[index]
    assert (near["outcome"], near["total"], len(near["matches"])) == ("near", 5, 5)  # type: ignore[arg-type]
    assert (suggested["outcome"], suggested["roads"]) == ("none", ["시험남로"])
    assert related["matches"][0]["matched_lot"] == "가상동 900-1"  # type: ignore[index]


def test_the_limit(built: TestClient) -> None:
    body = search(built, "시험로", limit=3)
    default = search(built, "시험로")

    assert (len(body["matches"]), body["total"]) == (3, 81)  # type: ignore[arg-type]
    assert len(default["matches"]) == 10  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": ""},
        {"q": "가" * 101},
        {"q": TYPED, "limit": 0},
        {"q": TYPED, "limit": 21},
        {"q": TYPED, "limit": "많이"},
    ],
)
def test_wrong_parameters_are_refused_without_echo(
    built: TestClient, params: dict[str, object]
) -> None:
    response = built.get(SEARCH, params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert TYPED not in response.text
    assert "가가가" not in response.text
    assert "많이" not in response.text


def test_the_summary_is_served_without_the_file_list(built: TestClient) -> None:
    body = built.get(SUMMARY).json()

    assert body["available"] is True
    result = body["result"]
    assert result["schema_version"] == 1
    assert result["address_count"] == len(support.ADDRESSES)
    assert len(result["places"]) == 6
    assert result["notes"] == list(NOTES)
    assert result["official"] is None
    assert "files" not in result


def test_official_entrances_and_withheld_places_are_served(built_dir: Path, tmp_path: Path) -> None:
    data_dir = Path(shutil.copytree(built_dir, tmp_path / "data"))
    build_address(data_dir, entrances=support.entrance_file(tmp_path))
    client = client_for(data_dir)

    exact = search(client, "시험로 1")["matches"][0]["place"]  # type: ignore[index]
    withheld = search(client, "시험로 2")["matches"][0]["place"]  # type: ignore[index]
    result = client.get(SUMMARY).json()["result"]

    assert (exact["source"], exact["basis"]) == ("official", "entrance")
    assert (exact["within_m"], exact["area_name"]) == (None, None)
    assert exact["lon"] is not None
    assert (withheld["source"], withheld["basis"]) == ("area", "withheld")
    assert (withheld["lon"], withheld["lat"], withheld["within_m"]) == (None, None, None)
    assert withheld["area_name"] == "가상동"
    assert set(result["official"]) == {"matched", "withheld", "unmatched", "sha256"}
    assert (result["official"]["matched"], result["official"]["withheld"]) == (2, 1)
    assert result["notes"] == [*NOTES, OFFICIAL_NOTE]
    assert result["places"][0]["source"] == "official"
    assert result["places"][0]["count"] == 2


def test_a_broken_table_is_a_503(built_dir: Path, tmp_path: Path) -> None:
    data_dir = Path(shutil.copytree(built_dir, tmp_path / "data"))
    client = client_for(data_dir)
    search(client, TYPED)
    table = data_dir / "address" / "addresses.parquet"
    table.write_bytes(table.read_bytes()[:-10])

    response = client.get(SEARCH, params={"q": TYPED})

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "data_not_ready"
    assert "python -m chigis.address" in error["message"]
    assert str(data_dir) not in response.text
    # 요약은 표를 읽지 않는다.
    assert client.get(SUMMARY).status_code == 200


def test_a_broken_document_is_a_503_for_both(built_dir: Path, tmp_path: Path) -> None:
    data_dir = Path(shutil.copytree(built_dir, tmp_path / "data"))
    (data_dir / "address" / "address.json").write_text("{}", encoding="utf-8")
    client = client_for(data_dir)

    assert client.get(SEARCH, params={"q": TYPED}).status_code == 503
    assert client.get(SUMMARY).status_code == 503


def test_a_new_result_is_read_without_restart(tmp_path: Path, built_dir: Path) -> None:
    data_dir = tmp_path / "data"
    client = client_for(data_dir)
    assert search(client, TYPED)["available"] is False

    shutil.copytree(built_dir, data_dir)

    assert search(client, TYPED)["available"] is True


def test_the_queried_text_is_not_in_the_logs(
    built: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    access = logging.getLogger(ACCESS_LOGGER_NAME)
    with caplog.at_level(logging.DEBUG):
        built.get(SEARCH, params={"q": TYPED})
        built.get(SEARCH, params={"q": TYPED, "limit": 0})
        access.info(
            '%s - "%s %s HTTP/%s" %d',
            "127.0.0.1:1",
            "GET",
            f"{SEARCH}?q=%EC%8B%9C%ED%97%98%EB%A1%9C%202",
            "1.1",
            200,
        )

    logged = "\n".join(record.getMessage() for record in caplog.records if record.name != "httpx")
    assert TYPED not in logged
    assert "%EC%8B%9C" not in logged
    assert f'"GET {SEARCH} HTTP/1.1" 200' in logged


def test_an_unexpected_error_does_not_log_the_text(
    built: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(self: AddressStore) -> None:
        raise RuntimeError(f"시험용 오류: {TYPED}")

    monkeypatch.setattr(AddressStore, "index", broken)

    with caplog.at_level(logging.ERROR):
        response = built.get(SEARCH, params={"q": TYPED})

    assert response.status_code == 500
    assert TYPED not in response.text
    assert TYPED not in caplog.text
    assert "RuntimeError" in caplog.text


def test_the_paths_are_in_the_schema(built: TestClient) -> None:
    paths = built.get("/api/openapi.json").json()["paths"]

    assert SEARCH in paths
    assert SUMMARY in paths
    assert "503" in paths[SEARCH]["get"]["responses"]

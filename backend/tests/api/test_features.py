"""`GET /api/v1/features`. 결과 파일은 시험용이며 분석 결과(manifest.json)는 없다."""

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chigis.config import Settings
from tests.api.support import client_for
from tests.support import make_app

URL = "/api/v1/features"
# 결과 파일로 상태를 정하는 기능. workflow는 설정으로 정한다.
RESULTS = (
    "georef",
    "graph",
    "oldmap",
    "embedding",
    "timeline",
    "terrain",
    "literature",
    "laws",
    "runs",
)
NAMES = (*RESULTS, "workflow")
ALL_MISSING = dict.fromkeys(NAMES, "missing")
ALL_AVAILABLE = {**dict.fromkeys(RESULTS, "available"), "workflow": "missing"}
SAMPLES = Path(__file__).parent / "extension_samples"


def sample(name: str) -> str:
    """정상 문서. 옛 지도 읽기는 형식을 채우기 전이라 예시가 없으면 판 번호만 쓴다."""
    example = SAMPLES / f"{name}.json"
    if name == "oldmap" and not example.is_file():
        return '{"schema_version": 1}'
    return example.read_text(encoding="utf-8")


def result_file(data_dir: Path, name: str) -> Path:
    return data_dir / name / f"{name}.json"


def write(data_dir: Path, name: str, content: str) -> None:
    path = result_file(data_dir, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def statuses(client: TestClient) -> dict[str, str]:
    response = client.get(URL)
    assert response.status_code == 200
    body: dict[str, str] = response.json()
    return body


def test_without_any_result_file_everything_is_missing(tmp_path: Path) -> None:
    assert statuses(client_for(tmp_path / "data")) == ALL_MISSING


def test_one_answer_can_hold_all_three_states(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write(data_dir, "georef", sample("georef"))
    write(data_dir, "embedding", "{")

    assert statuses(client_for(data_dir)) == {
        **ALL_MISSING,
        "georef": "available",
        "embedding": "broken",
    }


def test_made_results_are_available_without_analysis_results(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    for name in RESULTS:
        if name != "oldmap":
            write(data_dir, name, sample(name))
    client = client_for(data_dir)

    without_oldmap = statuses(client)
    write(data_dir, "oldmap", sample("oldmap"))

    assert without_oldmap == {**ALL_AVAILABLE, "oldmap": "missing"}
    assert statuses(client) == ALL_AVAILABLE
    assert client.get("/api/v1/meta").status_code == 503


@pytest.mark.parametrize("how", ["cut", "unknown-field"])
@pytest.mark.parametrize("name", RESULTS)
def test_a_broken_file_changes_only_its_own_state(name: str, how: str, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    for each in RESULTS:
        write(data_dir, each, sample(each))
    whole = sample(name)
    if how == "cut":
        write(data_dir, name, whole[: len(whole) // 2])
    else:
        write(data_dir, name, json.dumps({**json.loads(whole), "unexpected": 1}))

    assert statuses(client_for(data_dir)) == {**ALL_AVAILABLE, name: "broken"}


@pytest.mark.parametrize("name", RESULTS)
def test_a_file_that_cannot_be_read_is_logged_once_and_its_path_is_nowhere(
    name: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    data_dir = tmp_path / "data"
    result_file(data_dir, name).mkdir(parents=True)
    client = client_for(data_dir)

    with caplog.at_level(logging.INFO):
        responses = [client.get(URL), client.get(URL), client.get(f"/api/v1/{name}")]

    assert [response.status_code for response in responses] == [200, 200, 503]
    assert responses[0].json() == {**ALL_MISSING, name: "broken"}
    for response in responses:
        assert str(data_dir) not in response.text
    # 원인은 저장소가 한 번 남기고, 이 주소는 다시 남기지 않는다.
    assert [r.name for r in caplog.records if r.name.startswith("chigis")] == ["chigis.results"]
    assert str(data_dir) not in caplog.text


@pytest.mark.parametrize("name", RESULTS)
def test_the_next_request_sees_a_file_made_broken_or_removed(name: str, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    client = client_for(data_dir)
    seen = [statuses(client)[name]]

    write(data_dir, name, "{")
    seen.append(statuses(client)[name])
    write(data_dir, name, sample(name))
    seen.append(statuses(client)[name])
    result_file(data_dir, name).unlink()
    seen.append(statuses(client)[name])

    assert seen == ["missing", "broken", "available", "missing"]


def test_the_georef_tiles_are_left_to_their_own_address(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    # 예시 georef.json이 가리키는 타일 파일은 만들지 않았다.
    write(data_dir, "georef", sample("georef"))
    client = client_for(data_dir)

    assert statuses(client)["georef"] == "available"
    assert client.get("/tiles/georef.pmtiles").status_code == 503


@pytest.mark.parametrize("name", ["timeline", "terrain"])
def test_other_tiles_are_left_to_their_own_address_too(name: str, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write(data_dir, name, sample(name))
    client = client_for(data_dir)

    assert statuses(client)[name] == "available"
    assert client.get(f"/tiles/{name}.pmtiles").status_code == 503


@pytest.mark.parametrize("there", ["nothing", "not-a-database", "folder"])
def test_workflow_is_available_when_a_database_file_is_named(
    there: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """파일은 열어 보지 않는다. 그 자리에 무엇이 있든, 없든 같다."""
    database = tmp_path / "records" / "workflow.sqlite3"
    if there != "nothing":
        database.parent.mkdir()
        if there == "folder":
            database.mkdir()
        else:
            database.write_bytes(b"not a database")
    data_dir = tmp_path / "data"
    settings = Settings(
        _env_file=None,
        data_dir=data_dir,
        frontend_dir=data_dir / "no-frontend",
        workflow_db=database,
    )
    client = TestClient(make_app(settings), raise_server_exceptions=False)

    with caplog.at_level(logging.INFO):
        response = client.get(URL)

    assert response.json() == {**ALL_MISSING, "workflow": "available"}
    assert str(tmp_path) not in response.text + caplog.text
    assert database.parent.exists() == (there != "nothing")


def test_openapi_describes_the_answer_without_an_error_state(tmp_path: Path) -> None:
    schema = client_for(tmp_path / "data").get("/api/openapi.json").json()

    operation = schema["paths"][URL]["get"]
    assert operation["tags"] == ["features"]
    assert "503" not in operation["responses"]
    reference = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    answer = schema["components"]["schemas"][reference.rsplit("/", 1)[-1]]
    assert answer["additionalProperties"] is False
    assert answer["required"] == list(NAMES)
    for name in NAMES:
        assert answer["properties"][name]["enum"] == ["available", "missing", "broken"]

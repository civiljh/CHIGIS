"""`GET /api/v1/meta`의 `model_comparison`. 모든 값은 시험용 인공 값이다."""

import copy
import json
import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from chigis.compare.params import COMPARISON_FILE
from chigis.risk.outputs import json_bytes
from tests.api.support import client_for, strict_json
from tests.compare.support import make_context, stub_payload
from tests.store import support
from tests.support import error_envelope

NOT_READY = error_envelope(
    "data_not_ready",
    "분석 데이터가 아직 없습니다. backend 폴더에서 uv run chigis fetch와 "
    "uv run chigis build를 차례로 실행하세요.",
)
# 비교 결과 파일만 읽지 못할 때는 `chigis build`가 아니라 비교를 다시 하라고 안내한다.
UNREADABLE = error_envelope(
    "data_not_ready",
    "모델 비교 결과(model_comparison.json)를 읽을 수 없습니다. chigis compare-models를 다시 "
    "실행하거나 이 파일을 지운 뒤 다시 시도하세요.",
)
# 응답에 싣는 키(순서까지). `sensitivity`와 `package_versions`는 싣지 않는다.
KEYS = [
    "analysis_id",
    "created_at",
    "site_count",
    "block_count",
    "interval_percent",
    "bootstrap_runs",
    "seed",
    "models",
    "by_buffer",
    "adoption",
    "findings",
    "caveats",
]


@pytest.fixture(scope="module")
def document(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    context, _ = make_context(tmp_path_factory.mktemp("comparison"))
    return stub_payload(context, support.DEFAULT_ID)


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("data")
    support.build_world(path)
    return path


@pytest.fixture(scope="module")
def client(data_dir: Path) -> TestClient:
    return client_for(data_dir)


@pytest.fixture
def comparison_file(data_dir: Path) -> Any:
    path = data_dir / "build" / COMPARISON_FILE
    yield path
    path.unlink(missing_ok=True)


def meta(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/v1/meta")
    assert response.status_code == 200, response.text
    body = strict_json(response.text)
    assert isinstance(body, dict)
    return body


def test_without_a_comparison_it_is_null(client: TestClient) -> None:
    body = meta(client)

    assert list(body)[-1] == "model_comparison"
    assert body["model_comparison"] is None


def test_the_comparison_of_this_analysis_is_included_as_it_is(
    client: TestClient, comparison_file: Path, document: dict[str, Any]
) -> None:
    comparison_file.write_bytes(json_bytes(document))

    shown = meta(client)["model_comparison"]

    assert list(shown) == KEYS
    assert shown == {key: document[key] for key in KEYS}
    assert [item["buffer_m"] for item in shown["by_buffer"]] == [0, 1000, 2000, 3000, 5000]
    assert list(shown["by_buffer"][0]["full"]) == [
        "current",
        "random_forest",
        "xgboost",
        "ensemble",
    ]


def test_only_totals_are_shown(
    client: TestClient, comparison_file: Path, document: dict[str, Any]
) -> None:
    comparison_file.write_bytes(json_bytes(document))

    text = json.dumps(meta(client)["model_comparison"], ensure_ascii=False)

    for word in ("시험용 유산", '"lon"', '"lat"', '"geometry"', '"heritage_code"', '"sensitivity"'):
        assert word not in text


def test_another_analysis_is_not_shown_even_if_its_form_is_different(
    client: TestClient, comparison_file: Path
) -> None:
    comparison_file.write_bytes(json_bytes({"analysis_id": "R1-old", "by_buffer": "예전 형식"}))

    assert meta(client)["model_comparison"] is None


def changed(document: dict[str, Any], *path: str | int, value: Any = None) -> bytes:
    """`path`의 값을 `value`로 바꾼 사본. `value`가 없으면 지운다."""
    copied: Any = copy.deepcopy(document)
    target = copied
    for key in path[:-1]:
        target = target[key]
    if value is None:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return json.dumps(copied, ensure_ascii=False).encode("utf-8")


@pytest.mark.parametrize(
    "broken",
    [
        lambda document: b"{",
        lambda document: b"[]",
        lambda document: b"{}",
        lambda document: changed(document, "by_buffer"),
        lambda document: changed(document, "adoption", "rule"),
        lambda document: changed(document, "by_buffer", 0, "full", "xgboost"),
        lambda document: changed(document, "created_at", value="어제"),
        lambda document: changed(document, "by_buffer", 0, "full", "current", 0, "low", value="?"),
        lambda document: json.dumps({**document, "site_count": float("nan")}).encode("utf-8"),
    ],
    ids=[
        "cut",
        "list",
        "no-id",
        "no-by-buffer",
        "no-rule",
        "no-model",
        "bad-date",
        "bad-number",
        "nan",
    ],
)
def test_a_broken_file_is_an_error_not_null(
    client: TestClient,
    comparison_file: Path,
    document: dict[str, Any],
    broken: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    comparison_file.write_bytes(broken(document))

    with caplog.at_level(logging.ERROR):
        response = client.get("/api/v1/meta")

    assert response.status_code == 503
    assert response.json() == UNREADABLE
    assert COMPARISON_FILE in caplog.text


def test_without_a_result_the_message_is_about_the_analysis(tmp_path: Path) -> None:
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / COMPARISON_FILE).write_bytes(b"{")

    response = client_for(tmp_path).get("/api/v1/meta")

    assert (response.status_code, response.json()) == (503, NOT_READY)

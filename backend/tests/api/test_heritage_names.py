"""`GET /api/v1/heritage-names` (ADR-0014). 값은 모두 시험용 인공 값이다."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chigis.i18n import names
from tests.api.support import client_for, strict_json

URL = "/api/v1/heritage-names"
KOREAN_NOTE = "영어 이름은 참고용이며 공식 이름이 아닙니다."
ENGLISH_NOTE = "English names are unofficial."


@pytest.fixture(autouse=True)
def _synthetic_names(monkeypatch: pytest.MonkeyPatch) -> None:
    # S1·S2만 표에 둔다. S3는 표에 없는 유산이다.
    monkeypatch.setitem(names.heritage_names(), "시험용 사적 1", "Test Historic Site 1")
    monkeypatch.setitem(names.heritage_names(), "시험용 보물 2", "Test Treasure 2")


def test_codes_are_mapped_to_english_names(built: TestClient) -> None:
    response = built.get(URL)

    assert response.status_code == 200, response.text
    assert strict_json(response.text) == {
        "names": {"S1": "Test Historic Site 1", "S2": "Test Treasure 2"},
        "note": KOREAN_NOTE,
    }
    assert response.headers["content-language"] == "ko"


def test_the_note_follows_the_language(built: TestClient) -> None:
    response = built.get(URL, headers={"Accept-Language": "en"})

    assert response.json()["note"] == ENGLISH_NOTE
    assert response.json()["names"] == built.get(URL).json()["names"]
    assert response.headers["content-language"] == "en"


def test_without_an_analysis_it_answers_like_the_other_routes(tmp_path: Path) -> None:
    client = client_for(tmp_path)

    response = client.get(URL, headers={"Accept-Language": "en"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "data_not_ready"
    assert response.json()["error"]["message"].startswith("There is no analysis data yet.")

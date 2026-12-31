"""후속 기능의 결과 주소. 결과 파일은 시험용이며 분석 결과(manifest.json)는 없다."""

import json
import logging
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.api.support import client_for
from tests.support import error_envelope

NOT_AVAILABLE = {"available": False, "result": None}
# 결과 형식을 채운 작업은 `extension_samples/<이름>.json`에 정상 문서의 예시를 둔다.
SAMPLES = Path(__file__).parent / "extension_samples"
MINIMAL_SAMPLE = '{"schema_version": 1}'


class Feature(NamedTuple):
    name: str
    korean: str
    english: str
    document: str
    module: str = ""
    """명령의 모듈 이름. 주소의 이름과 다를 때만 적는다."""

    @property
    def command(self) -> str:
        return f"chigis.{self.module or self.name}"

    @property
    def url(self) -> str:
        return f"/api/v1/{self.name}"

    def file(self, data_dir: Path) -> Path:
        return data_dir / self.name / f"{self.name}.json"

    def sample(self) -> str:
        """정상 문서. 예시 파일이 없는 기능은 판 번호만 있는 문서를 쓴다."""
        example = SAMPLES / f"{self.name}.json"
        return example.read_text(encoding="utf-8") if example.is_file() else MINIMAL_SAMPLE

    def changed_sample(self, **fields: object) -> str:
        """정상 문서에서 적은 항목만 바꾸거나 더한 문서."""
        return json.dumps({**json.loads(self.sample()), **fields}, ensure_ascii=False)

    def unavailable(self) -> dict[str, object]:
        message = (
            f"{self.korean} 결과 파일을 사용할 수 없습니다. backend 폴더에서 "
            f"uv run python -m {self.command} 명령을 다시 실행하세요."
        )
        return error_envelope("data_not_ready", message)

    def unavailable_english(self) -> dict[str, object]:
        message = (
            f"The {self.english} result file cannot be used. In the backend folder, "
            f"run the command uv run python -m {self.command} again."
        )
        return error_envelope("data_not_ready", message)


FEATURES = (
    Feature("georef", "자동 위치 맞춤", "automatic alignment", "GeorefDocument"),
    Feature("graph", "관계 그래프", "heritage connections", "GraphDocument"),
    Feature("oldmap", "옛 지도 읽기", "old map reading", "OldmapDocument"),
    Feature("embedding", "사전학습 모델", "pretrained model", "EmbeddingDocument"),
    Feature("timeline", "연도별 변화", "year-by-year change", "TimelineDocument"),
    Feature("terrain", "3D 지형", "3D terrain", "TerrainDocument"),
    Feature("literature", "문헌 검색", "literature search", "LiteratureDocument"),
    Feature("laws", "법령과 규제", "laws and regulations", "LawsDocument"),
    Feature("runs", "분석 기록", "analysis history", "RunsDocument", module="ops"),
)
each_feature = pytest.mark.parametrize("feature", FEATURES, ids=[f.name for f in FEATURES])


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


@each_feature
def test_without_a_result_file_the_answer_is_not_available(
    feature: Feature, tmp_path: Path
) -> None:
    response = client_for(tmp_path / "data").get(feature.url)

    assert (response.status_code, response.json()) == (200, NOT_AVAILABLE)


@each_feature
def test_a_made_result_is_served_without_analysis_results(feature: Feature, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write(feature.file(data_dir), feature.sample())
    client = client_for(data_dir)

    response = client.get(feature.url)

    assert response.status_code == 200
    assert response.json() == {"available": True, "result": json.loads(feature.sample())}
    assert client.get("/api/v1/meta").status_code == 503


@each_feature
@pytest.mark.parametrize("how", ["broken-json", "unknown-field", "other-version", "folder"])
def test_a_result_that_cannot_be_used_is_an_error_not_an_empty_answer(
    feature: Feature, how: str, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    data_dir = tmp_path / "data"
    if how == "folder":
        feature.file(data_dir).mkdir(parents=True)
    else:
        content = {
            "broken-json": "{",
            "unknown-field": feature.changed_sample(unexpected=1),
            "other-version": feature.changed_sample(schema_version=2),
        }[how]
        write(feature.file(data_dir), content)
    client = client_for(data_dir)

    with caplog.at_level(logging.INFO):
        responses = [client.get(feature.url), client.get(feature.url)]

    for response in responses:
        assert (response.status_code, response.json()) == (503, feature.unavailable())
        assert str(data_dir) not in response.text
    [message] = [r.getMessage() for r in caplog.records if r.name == "chigis.results"]
    assert f"{feature.name}.json" in message
    # 바꾼 항목 때문에 거절해야 한다. 예시에 빠진 항목이 있으면 그 이름이 함께 적힌다.
    wrong = {"unknown-field": "unexpected", "other-version": "schema_version"}.get(how)
    assert wrong is None or message.endswith(f"(항목: {wrong})")
    assert str(data_dir) not in caplog.text


@each_feature
def test_the_error_is_english_when_asked(feature: Feature, tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write(feature.file(data_dir), "{")

    response = client_for(data_dir).get(feature.url, headers={"Accept-Language": "en"})

    assert (response.status_code, response.json()) == (503, feature.unavailable_english())
    assert response.headers["content-language"] == "en"
    assert str(data_dir) not in response.text


@each_feature
def test_a_running_server_sees_a_result_that_is_made_broken_and_removed(
    feature: Feature, tmp_path: Path
) -> None:
    data_dir = tmp_path / "data"
    client = client_for(data_dir)
    assert client.get(feature.url).json() == NOT_AVAILABLE

    write(feature.file(data_dir), "{")
    assert client.get(feature.url).status_code == 503

    write(feature.file(data_dir), feature.sample())
    assert client.get(feature.url).json()["available"] is True

    feature.file(data_dir).unlink()
    assert client.get(feature.url).json() == NOT_AVAILABLE


def test_broken_results_leave_the_other_features_working(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    for feature in FEATURES:
        write(feature.file(data_dir), "{")
    client = client_for(data_dir)

    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/history-map").json() == {"available": False, "map": None}


@each_feature
def test_openapi_describes_the_address(feature: Feature, tmp_path: Path) -> None:
    schema = client_for(tmp_path / "data").get("/api/openapi.json").json()

    operation = schema["paths"][feature.url]["get"]
    assert operation["tags"] == [feature.name]
    assert feature.command in operation["responses"]["503"]["description"]
    reference = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    answer = schema["components"]["schemas"][reference.rsplit("/", 1)[-1]]
    assert answer["required"] == ["available", "result"]
    assert answer["properties"]["result"]["anyOf"] == [
        {"$ref": f"#/components/schemas/{feature.document}"},
        {"type": "null"},
    ]

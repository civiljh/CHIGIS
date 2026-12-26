"""`python -m chigis.graph` 명령. 입력은 지어낸 data 폴더이고 데이터베이스는 쓰지 않는다."""

import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from chigis.config import REPO_ROOT
from chigis.graph import __main__ as command
from chigis.graph.postgis import describe_target
from chigis.graph.result import GraphDocument
from tests.graph.data import code, write_data

# 주소에 심어 두고 어디에도 나오지 않는지 보는 가짜 비밀번호
PLANTED = "s3cret-pass"
HIDDEN = "접속 대상은 적지 않음: 주소의 모양을 확인하세요"


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = write_data(tmp_path / "data")
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(data))
    return data


def output(data_dir: Path) -> Path:
    return data_dir / "graph" / "graph.json"


def test_the_command_writes_the_file_and_a_korean_summary(
    data_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command.main([]) == 0

    document = GraphDocument.model_validate_json(output(data_dir).read_bytes())
    assert document.spatial.method == "shapely"
    shown = capsys.readouterr().out
    assert "graph/graph.json을 만들었습니다" in shown
    assert "유산 6건 · 대상 9개(인물 6, 절 2, 문헌 1) · 글의 관계 12건" in shown
    assert "공간 관계 7건(겹침 1, 안에 있음 1, 같은 도형 0, 500m 안 5)" in shown
    assert "모호해서 잇지 않은 이름: 선덕왕 1" in shown
    assert "재위 연도 검산 3건 중 연표와 맞지 않음 1건" in shown
    assert "대상이 없는 유산 1건, 대상도 공간 관계도 없는 유산 1건" in shown
    assert "Shapely로 만들었습니다" in shown
    assert str(data_dir) not in shown


def test_a_failed_run_says_what_to_do_and_keeps_the_old_file(
    data_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output(data_dir).parent.mkdir()
    output(data_dir).write_text("이전 결과", encoding="utf-8")
    (data_dir / "build" / "context.gpkg").unlink()

    assert command.main([]) == 1

    shown = capsys.readouterr()
    assert shown.err.startswith("오류: context.gpkg")
    assert "uv run chigis build" in shown.err
    assert "그대로 둡니다" in shown.err
    assert output(data_dir).read_text(encoding="utf-8") == "이전 결과"


def test_a_bad_setting_is_reported_without_a_traceback(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_PORT", "열")

    assert command.main([]) == 2
    assert "설정 값이 올바르지 않습니다" in capsys.readouterr().err
    assert not output(data_dir).exists()


def test_the_help_is_korean(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        command.main(["--help"])

    assert stopped.value.code == 0
    assert "지정·보호구역" in capsys.readouterr().out


def test_a_database_url_without_psycopg_explains_how_to_install_it(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CHIGIS_DATABASE_URL", f"postgresql://someone:{PLANTED}@db.invalid/graph")
    monkeypatch.setitem(sys.modules, "psycopg", None)  # import가 ImportError를 낸다

    assert command.main([]) == 1

    shown = capsys.readouterr()
    assert "uv sync --group postgis" in shown.err
    assert "CHIGIS_DATABASE_URL을 비우세요" in shown.err
    assert PLANTED not in shown.out + shown.err
    assert not output(data_dir).exists()


def test_the_database_url_is_not_part_of_the_settings_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHIGIS_DATABASE_URL", f"postgresql://someone:{PLANTED}@db.invalid/graph")

    settings = command.GraphSettings()

    assert PLANTED not in repr(settings)
    assert settings.database_url is not None
    assert PLANTED in settings.database_url.get_secret_value()


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        ({"host": "db.example", "dbname": "chigis"}, "호스트 db.example, 데이터베이스 chigis"),
        ({"host": "/run/pg", "dbname": "chigis"}, "호스트 /run/pg, 데이터베이스 chigis"),
        ({}, "호스트 (기본), 데이터베이스 (기본)"),
        # `user:p@<비밀번호>/x@h/db`: 비밀번호 조각이 호스트가 되고 나머지가 이름이 된다.
        ({"host": PLANTED, "dbname": "x@h/db"}, HIDDEN),
        # `user:p@<비밀번호>:x@h/db`: 비밀번호 조각이 호스트, 뒤가 포트가 된다.
        ({"host": PLANTED, "port": "x@h", "dbname": "db"}, HIDDEN),
        # 잘못 쓴 주소에서는 비밀번호가 호스트나 이름 자리에 올 수 있다.
        ({"host": f"{PLANTED}@db", "dbname": f"a:{PLANTED}@b"}, HIDDEN),
    ],
)
def test_only_the_host_and_database_name_are_described(
    parts: dict[str, str], expected: str
) -> None:
    driver = SimpleNamespace(conninfo=SimpleNamespace(conninfo_to_dict=lambda url: parts))

    assert describe_target(driver, f"postgresql://{PLANTED}") == expected


def test_an_unreadable_url_is_not_repeated() -> None:
    def fail(url: str) -> dict[str, str]:
        raise ValueError(url)

    driver = SimpleNamespace(conninfo=SimpleNamespace(conninfo_to_dict=fail))

    assert describe_target(driver, f"nonsense {PLANTED}") == "접속 주소를 읽을 수 없음"


def test_the_summary_names_the_postgis_version() -> None:
    from datetime import date

    from chigis.graph.result import GraphInputs, GraphSpatial, GraphSummary

    document = GraphDocument(
        schema_version=1,
        created_at=date(2026, 12, 24),
        analysis_id="R1-0000000000",
        inputs=GraphInputs(
            context_sha256="0" * 64,
            attributes_sha256="1" * 64,
            descriptions_sha256="2" * 64,
            dictionary_sha256="3" * 64,
            dictionary_version=1,
        ),
        spatial=GraphSpatial(
            near_distance_m=500.0, method="postgis", postgis_version="3.6.4", verified=True
        ),
        heritage=[],
        entities=[],
        sentences={},
        mentions=[],
        relations=[],
        summary=GraphSummary(
            heritage_count=0,
            entity_count=0,
            mention_count=0,
            relation_count=0,
            ambiguous_names=[],
            regnal_checked=0,
            regnal_mismatched=0,
            heritage_without_mention=0,
            heritage_without_relation=0,
        ),
        notes=[],
    )

    lines = command.summary_lines(document)

    assert "PostGIS 3.6.4로 만들고 Shapely로 검산해 같았습니다." in lines[-1]
    assert code(1) not in "".join(lines)


def test_the_env_example_leaves_the_database_url_empty(tmp_path: Path) -> None:
    dotenv = tmp_path / ".env"
    shutil.copyfile(REPO_ROOT / ".env.example", dotenv)

    assert "\nCHIGIS_DATABASE_URL=\n" in dotenv.read_text(encoding="utf-8")
    assert command.GraphSettings(_env_file=dotenv).database_url is None

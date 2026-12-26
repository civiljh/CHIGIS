"""PostGIS 계산과 `chigis_graph` 스키마. `CHIGIS_TEST_DATABASE_URL`이 있을 때만 실행한다.

그 데이터베이스의 `chigis_graph`, 시험용 스키마·테이블을 지우고 새로 만드는 시험이므로 버려도 되는
데이터베이스를 지정한다. 확장이 없는 데이터베이스 시험은 데이터베이스를 만들 권한이 필요하다.
"""

import os
import shutil
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from chigis.graph import __main__ as command
from chigis.graph import build as build_module
from chigis.graph.build import build_document
from chigis.graph.errors import GraphError
from chigis.graph.postgis import sql_text
from chigis.graph.result import GraphDocument
from tests.graph.data import SITES, code, write_data

URL = os.environ.get("CHIGIS_TEST_DATABASE_URL", "")
if not URL:
    pytest.skip(
        "CHIGIS_TEST_DATABASE_URL이 없어 PostGIS 시험을 건너뜁니다.", allow_module_level=True
    )
psycopg = pytest.importorskip(
    "psycopg", reason="psycopg가 없습니다. `uv sync --group postgis` 환경에서 실행하세요."
)

DAY = date(2026, 12, 24)
# 주소에 심어 두고 어디에도 나오지 않는지 보는 가짜 비밀번호
PLANTED = "s3cret-pass"
TABLES = ("heritage", "entity", "mention", "spatial_relation")


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_data(tmp_path_factory.mktemp("postgis") / "data")


def run(query: str, url: str = URL) -> list[tuple[Any, ...]]:
    with psycopg.connect(url, autocommit=True) as connection:
        cursor = connection.execute(query)
        return [] if cursor.description is None else cursor.fetchall()


def counts(url: str = URL) -> dict[str, int]:
    return {
        table: run(f"SELECT count(*) FROM chigis_graph.{table}", url)[0][0]  # noqa: S608
        for table in TABLES
    }


@pytest.fixture
def clean() -> Iterator[None]:
    """다른 스키마의 테이블을 만들어 두고, 시험 뒤에 만든 것을 모두 지운다."""
    run("DROP SCHEMA IF EXISTS chigis_graph CASCADE")
    run("DROP TABLE IF EXISTS public.graph_keep")
    run("CREATE TABLE public.graph_keep (note text); INSERT INTO public.graph_keep VALUES ('남음')")
    yield
    run("DROP SCHEMA IF EXISTS chigis_graph CASCADE")
    run("DROP SCHEMA IF EXISTS graph_other CASCADE")
    run("DROP TABLE IF EXISTS public.graph_keep")


def test_postgis_gives_the_same_relations_as_shapely(data_dir: Path, clean: None) -> None:
    alone = build_document(data_dir, database_url=None, created_at=DAY)

    checked = build_document(data_dir, database_url=URL, created_at=DAY)

    assert checked.spatial.method == "postgis"
    assert checked.spatial.verified is True
    assert checked.spatial.postgis_version == run("SELECT PostGIS_Lib_Version()")[0][0]
    assert checked.model_dump(exclude={"spatial"}) == alone.model_dump(exclude={"spatial"})
    assert counts() == {"heritage": 6, "entity": 9, "mention": 12, "spatial_relation": 7}
    assert run("SELECT note FROM public.graph_keep") == [("남음",)]


def test_the_tables_hold_the_geometry_and_the_evidence(data_dir: Path, clean: None) -> None:
    document = build_document(data_dir, database_url=URL, created_at=DAY)

    srids = run("SELECT DISTINCT ST_SRID(u) FROM chigis_graph.heritage")
    assert srids == [(5179,)]
    assert run(
        f"SELECT d IS NULL, p IS NULL FROM chigis_graph.heritage WHERE code = '{code(3)}'"  # noqa: S608
    ) == [(True, False)]
    stored = run(
        "SELECT heritage_code, entity_id, sentence, start_pos, end_pos "
        "FROM chigis_graph.mention WHERE via = 'text'"
    )
    expected = sorted(
        (m.heritage, m.entity, document.sentences[m.heritage][o.sentence], o.start, o.end)
        for m in document.mentions
        for o in m.occurrences
    )
    assert sorted(stored) == expected
    names = run("SELECT heritage_code, entity_id FROM chigis_graph.mention WHERE via = 'name'")
    assert sorted(names) == sorted(
        (m.heritage, m.entity) for m in document.mentions if "name" in m.via
    )


def test_a_second_run_replaces_only_its_own_tables(
    data_dir: Path, tmp_path: Path, clean: None
) -> None:
    build_document(data_dir, database_url=URL, created_at=DAY)
    fewer = write_data(tmp_path / "data", SITES[:2])

    build_document(fewer, database_url=URL, created_at=DAY)

    assert counts()["heritage"] == 2
    assert run("SELECT note FROM public.graph_keep") == [("남음",)]


def test_a_mismatch_keeps_the_previous_tables(
    data_dir: Path, tmp_path: Path, clean: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_document(data_dir, database_url=URL, created_at=DAY)
    fewer = write_data(tmp_path / "data", SITES[:2])
    monkeypatch.setattr(build_module, "first_difference", lambda *_: "시험용 차이")

    with pytest.raises(GraphError, match=r"공간 관계가 다릅니다\. 시험용 차이"):
        build_document(fewer, database_url=URL, created_at=DAY)

    assert counts()["heritage"] == 6


def test_something_that_depends_on_the_tables_is_not_dropped_with_them(
    data_dir: Path, clean: None
) -> None:
    build_document(data_dir, database_url=URL, created_at=DAY)
    run("CREATE SCHEMA graph_other")
    run("CREATE VIEW graph_other.names AS SELECT name FROM chigis_graph.heritage")

    with pytest.raises(GraphError, match="다른 객체가 chigis_graph의 테이블을 참조합니다"):
        build_document(data_dir, database_url=URL, created_at=DAY)

    assert run("SELECT count(*) FROM graph_other.names") == [(6,)]


def test_an_object_this_command_did_not_make_is_not_dropped(data_dir: Path, clean: None) -> None:
    run("CREATE SCHEMA chigis_graph")
    run("CREATE TABLE chigis_graph.mine (note text)")

    with pytest.raises(GraphError, match="이 명령이 만들지 않은 것"):
        build_document(data_dir, database_url=URL, created_at=DAY)

    assert run("SELECT count(*) FROM chigis_graph.mine") == [(0,)]


@pytest.fixture
def database(request: pytest.FixtureRequest) -> Iterator[str]:
    """빈 데이터베이스를 하나 만든다. 매개변수는 만든 뒤 실행할 SQL이다."""
    name = "chigis_graph_test_extra"
    run(f"DROP DATABASE IF EXISTS {name}")
    run(f"CREATE DATABASE {name}")
    url = psycopg.conninfo.make_conninfo(URL, dbname=name)
    for statement in request.param:
        run(statement, url)
    yield url
    run(f"DROP DATABASE {name}")


@pytest.mark.parametrize("database", [()], indirect=True)
def test_a_database_without_postgis_is_left_alone(data_dir: Path, database: str) -> None:
    with pytest.raises(GraphError, match="PostGIS 확장이 없습니다"):
        build_document(data_dir, database_url=database, created_at=DAY)

    assert run("SELECT count(*) FROM pg_namespace WHERE nspname = 'chigis_graph'", database) == [
        (0,)
    ]
    assert run("SELECT count(*) FROM pg_extension WHERE extname = 'postgis'", database) == [(0,)]


@pytest.mark.parametrize(
    "database", [("CREATE SCHEMA gis", "CREATE EXTENSION postgis SCHEMA gis")], indirect=True
)
def test_postgis_in_another_schema_is_found(data_dir: Path, database: str) -> None:
    document = build_document(data_dir, database_url=database, created_at=DAY)

    assert document.spatial.verified is True
    assert counts(database)["spatial_relation"] == 7


def test_the_example_queries_run(data_dir: Path, clean: None) -> None:
    build_document(data_dir, database_url=URL, created_at=DAY)
    lines = sql_text("examples.sql").splitlines()
    statements = "\n".join(line for line in lines if not line.startswith("--")).split(";")
    queries = [s.strip() for s in statements if s.strip()]

    results = [run(query) for query in queries]

    assert len(results) == 5
    assert all(results), [len(r) for r in results]
    assert ("선덕여왕", "경주 분황사 시험탑", "경주 시험 석불", "overlap", 400.0) in results[0]
    assert ("원효", 1) in results[1]
    assert ("경주 시험 석불", "경주 분황사 시험탑", "person", "선덕여왕") in results[2]


def test_the_connection_error_does_not_repeat_the_password(data_dir: Path) -> None:
    url = f"postgresql://someone:{PLANTED}@/nothing?host=/nonexistent"

    with pytest.raises(GraphError) as caught:
        build_document(data_dir, database_url=url, created_at=DAY)

    assert "PostGIS에 연결하지 못했습니다" in str(caught.value)
    assert "호스트 /nonexistent, 데이터베이스 nothing" in str(caught.value)
    assert PLANTED not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize(
    "url",
    [
        f"postgresql://someone:{PLANTED}@[broken/x",
        f"password={PLANTED} host",
        # 인코딩하지 않은 `@`: libpq는 비밀번호의 뒷부분을 호스트로 읽는다.
        # 찾을 수 없는 이름(.invalid)이라 어디에도 접속하지 않는다.
        f"postgresql://someone:p@{PLANTED}.invalid/x@h/db",
        f"postgresql://someone:p@{PLANTED}.invalid:x@h/db",
        f"postgresql://someone:p@{PLANTED}@h.invalid/db",
    ],
)
def test_a_badly_written_url_does_not_reveal_the_password(data_dir: Path, url: str) -> None:
    with pytest.raises(GraphError) as caught:
        build_document(data_dir, database_url=url, created_at=DAY)

    assert PLANTED not in str(caught.value)


def test_the_command_builds_with_the_database_from_the_environment(
    data_dir: Path,
    tmp_path: Path,
    clean: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    copy = tmp_path / "data"
    shutil.copytree(data_dir, copy)
    monkeypatch.setenv("CHIGIS_DATA_DIR", str(copy))
    monkeypatch.setenv("CHIGIS_DATABASE_URL", URL)

    assert command.main([]) == 0

    content = (copy / "graph" / "graph.json").read_bytes()
    assert GraphDocument.model_validate_json(content).spatial.method == "postgis"
    shown = capsys.readouterr().out
    assert "Shapely로 검산해 같았습니다" in shown
    assert URL.encode() not in content
    assert URL not in shown

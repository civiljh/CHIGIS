"""PostGIS로 공간 관계를 계산한다. `CHIGIS_DATABASE_URL`이 있을 때만 쓴다.

도형, 인물·절·문헌, 글의 관계를 `chigis_graph` 스키마에 넣고 `sql/`의 질의로 공간 관계를 만든다.
그 스키마의 테이블만 지우고 새로 만들며, 모두 한 트랜잭션이라 실패하면 이전 내용이 남는다.
psycopg는 선택 묶음(`postgis`)이라 실행할 때 가져온다. 접속 주소에는 비밀번호가 있을 수 있으므로
화면·로그·오류에 적지 않고 호스트와 데이터베이스 이름만 적는다.
"""

import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from typing import Any, Final

import shapely
from shapely.geometry.base import BaseGeometry

from chigis.graph.errors import GraphError
from chigis.graph.linking import Linked
from chigis.graph.sources import Site
from chigis.graph.spatial import NEAR_DISTANCE_M, Relation, relation_key
from chigis.zone.geometry import AREA_NOISE_M2

SCHEMA: Final = "chigis_graph"
_CONNECT_TIMEOUT_S: Final = 10
# 다른 객체가 참조하는 것을 지우려 할 때의 SQLSTATE
_DEPENDENT_OBJECTS: Final = "2BP01"
_SAFE_HOST: Final = re.compile(r"[A-Za-z0-9._:\[\]/-]*")
_SAFE_PORT: Final = re.compile(r"[0-9]*")
_SAFE_NAME: Final = re.compile(r"[A-Za-z0-9._-]*")

_EXTENSION: Final = (
    "SELECT n.nspname FROM pg_extension AS e "
    "JOIN pg_namespace AS n ON n.oid = e.extnamespace WHERE e.extname = 'postgis'"
)
_SEARCH_PATH: Final = "SELECT set_config('search_path', quote_ident(%s) || ', public', true)"
_INSERT_HERITAGE: Final = (
    "INSERT INTO chigis_graph.heritage (code, name, designation, type, era, d, p, u) "
    "VALUES (%s, %s, %s, %s, %s, ST_GeomFromWKB(%s, 5179), ST_GeomFromWKB(%s, 5179), "
    "ST_GeomFromWKB(%s, 5179))"
)
_INSERT_ENTITY: Final = (
    "INSERT INTO chigis_graph.entity "
    "(id, kind, name, role, dynasty, reign_start, in_gyeongju, place, category) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
)
_INSERT_MENTION: Final = (
    "INSERT INTO chigis_graph.mention "
    "(heritage_code, entity_id, via, sentence, start_pos, end_pos, regnal_year, year, ok) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
)


@dataclass(frozen=True)
class PostgisResult:
    relations: list[Relation]
    version: str


def sql_text(name: str) -> str:
    return resources.files("chigis.graph").joinpath("sql", name).read_text(encoding="utf-8")


def _psycopg() -> Any:
    try:
        import psycopg
    except ImportError as error:
        raise GraphError(
            "PostGIS를 쓰려면 backend 폴더에서 `uv sync --group postgis`를 먼저 실행하세요. "
            "데이터베이스 없이 만들려면 CHIGIS_DATABASE_URL을 비우세요."
        ) from error
    return psycopg


def describe_target(psycopg: Any, url: str) -> str:
    """오류에 적는 접속 대상(호스트와 데이터베이스 이름).

    비밀번호의 `@`나 `/`를 인코딩하지 않으면 libpq는 비밀번호의 뒷부분을 호스트나 포트, 데이터베이스
    이름으로 읽는다. 그래서 셋 가운데 하나라도 모양이 이상하면 아무것도 적지 않는다.
    """
    try:
        parts = psycopg.conninfo.conninfo_to_dict(url)
    except Exception:  # 오류 문구에 주소가 들어 있을 수 있어 옮기지 않는다
        return "접속 주소를 읽을 수 없음"
    host, port, name = (str(parts.get(key) or "") for key in ("host", "port", "dbname"))
    shapes = ((_SAFE_HOST, host), (_SAFE_PORT, port), (_SAFE_NAME, name))
    if not all(pattern.fullmatch(value) for pattern, value in shapes):
        return "접속 대상은 적지 않음: 주소의 모양을 확인하세요"
    return f"호스트 {host or '(기본)'}, 데이터베이스 {name or '(기본)'}"


def _wkb(geometry: BaseGeometry | None) -> bytes | None:
    return None if geometry is None else shapely.to_wkb(geometry)


def _heritage_rows(sites: Sequence[Site]) -> list[tuple[object, ...]]:
    return [
        (
            s.code,
            s.name,
            s.designation,
            s.type,
            s.era,
            _wkb(s.shape.designated),
            _wkb(s.shape.protection),
            _wkb(s.shape.union),
        )
        for s in sites
    ]


def _entity_rows(linked: Linked) -> list[tuple[object, ...]]:
    return [
        (
            e.id,
            e.kind,
            e.name,
            e.role,
            e.dynasty,
            e.reign_start,
            e.in_gyeongju,
            e.place,
            e.category,
        )
        for e in linked.entities
    ]


def _mention_rows(linked: Linked) -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    for m in linked.mentions:
        if "name" in m.via:
            rows.append((m.heritage, m.entity, "name", None, None, None, None, None, None))
        for o in m.occurrences:
            sentence = linked.sentences[m.heritage][o.sentence]
            row = (m.heritage, m.entity, "text", sentence, o.start, o.end)
            rows.append((*row, o.regnal_year, o.year, o.ok))
    return rows


def _fill(cursor: Any, sites: Sequence[Site], linked: Linked) -> None:
    extension = cursor.execute(_EXTENSION).fetchone()
    if extension is None:
        raise GraphError(
            "이 데이터베이스에는 PostGIS 확장이 없습니다. 권한이 있는 사용자가 "
            "`CREATE EXTENSION postgis;`를 실행한 뒤 다시 실행하세요."
        )
    cursor.execute(_SEARCH_PATH, (extension[0],))
    cursor.execute(sql_text("schema.sql"))
    cursor.executemany(_INSERT_HERITAGE, _heritage_rows(sites))
    cursor.executemany(_INSERT_ENTITY, _entity_rows(linked))
    cursor.executemany(_INSERT_MENTION, _mention_rows(linked))
    values = {"noise": AREA_NOISE_M2, "near": NEAR_DISTANCE_M}
    cursor.execute(sql_text("overlap.sql"), values)
    cursor.execute(sql_text("inside.sql"), values)
    cursor.execute(sql_text("near.sql"), values)


def _result(cursor: Any) -> PostgisResult:
    rows = cursor.execute("SELECT a, b, kind, value FROM chigis_graph.spatial_relation").fetchall()
    relations = [Relation(a, b, kind, value) for a, b, kind, value in rows]
    version = cursor.execute("SELECT PostGIS_Lib_Version()").fetchone()[0]
    return PostgisResult(sorted(relations, key=relation_key), str(version))


def _explain(psycopg_error: Any, target: str) -> str:
    state = psycopg_error.sqlstate
    if state == _DEPENDENT_OBJECTS:
        return (
            f"{SCHEMA} 스키마에 이 명령이 만들지 않은 것이 있거나 다른 객체가 {SCHEMA}의 테이블을 "
            f"참조합니다. 그 객체를 옮기거나 지운 뒤 다시 실행하세요({target})."
        )
    # 서버가 보낸 첫 줄만 적는다. 접속 주소는 여기에 들어 있지 않다.
    detail = psycopg_error.diag.message_primary or type(psycopg_error).__name__
    return f"PostGIS 작업에 실패했습니다({target}, SQLSTATE {state or '없음'}): {detail}"


@contextmanager
def computed_relations(url: str, sites: Sequence[Site], linked: Linked) -> Iterator[PostgisResult]:
    """`chigis_graph`를 새로 채우고 공간 관계를 돌려준다.

    블록을 마치면 확정하고, 블록에서 예외가 나면(검산이 어긋나면) 모두 되돌린다.
    """
    psycopg = _psycopg()
    target = describe_target(psycopg, url)
    try:
        connection = psycopg.connect(url, connect_timeout=_CONNECT_TIMEOUT_S)
    except psycopg.Error:
        # 원래 오류 문구에는 주소의 일부가 들어 있을 수 있어 옮기지도 잇지도 않는다.
        raise GraphError(
            f"PostGIS에 연결하지 못했습니다({target}). 서버가 켜져 있는지, CHIGIS_DATABASE_URL의 "
            "사용자·비밀번호·데이터베이스 이름이 맞는지 확인하세요."
        ) from None
    try:
        with connection, connection.cursor() as cursor:
            _fill(cursor, sites, linked)
            yield _result(cursor)
    except psycopg.Error as error:
        raise GraphError(_explain(error, target)) from None

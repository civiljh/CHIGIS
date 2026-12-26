"""`python -m chigis.graph`: 지식 그래프 결과 파일을 만든다."""

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import SecretStr, ValidationError

from chigis.config import Settings
from chigis.graph.build import build_document
from chigis.graph.errors import GraphError
from chigis.graph.result import DIRNAME, DOCUMENT_NAME, GraphDocument
from chigis.risk.outputs import json_bytes, write_files


class GraphSettings(Settings):
    """공통 설정에 이 명령만 쓰는 데이터베이스 주소를 더한다(`CHIGIS_DATABASE_URL`, `.env`)."""

    database_url: SecretStr | None = None


def write_document(data_dir: Path, document: GraphDocument) -> None:
    """임시 파일로 쓴 뒤에 바꿔 넣는다. 실패하면 이전 파일이 남는다."""
    write_files(data_dir / DIRNAME, {DOCUMENT_NAME: json_bytes(document.model_dump(mode="json"))})


def summary_lines(document: GraphDocument) -> list[str]:
    summary = document.summary
    kinds = Counter(e.kind for e in document.entities)
    relations = Counter(r.kind for r in document.relations)
    ambiguous = ", ".join(f"{a.name} {a.count}" for a in summary.ambiguous_names) or "없음"
    spatial = document.spatial
    method = (
        f"PostGIS {spatial.postgis_version}로 만들고 Shapely로 검산해 같았습니다."
        if spatial.method == "postgis"
        else "Shapely로 만들었습니다(CHIGIS_DATABASE_URL이 없어 검산하지 않았습니다)."
    )
    return [
        f"{DIRNAME}/{DOCUMENT_NAME}을 만들었습니다(분석 {document.analysis_id}).",
        f"  유산 {summary.heritage_count}건 · 대상 {summary.entity_count}개"
        f"(인물 {kinds['person']}, 절 {kinds['temple']}, 문헌 {kinds['text']}) · "
        f"글의 관계 {summary.mention_count}건",
        f"  공간 관계 {summary.relation_count}건(겹침 {relations['overlap']}, "
        f"안에 있음 {relations['inside']}, 같은 도형 {relations['same']}, "
        f"500m 안 {relations['near']})",
        f"  모호해서 잇지 않은 이름: {ambiguous}",
        f"  재위 연도 검산 {summary.regnal_checked}건 중 연표와 맞지 않음 "
        f"{summary.regnal_mismatched}건",
        f"  대상이 없는 유산 {summary.heritage_without_mention}건, "
        f"대상도 공간 관계도 없는 유산 {summary.heritage_without_relation}건",
        f"  {method}",
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.graph",
        description=(
            "지정유산의 설명문과 지정·보호구역으로 data/graph/graph.json을 만듭니다. "
            "CHIGIS_DATABASE_URL이 있으면 PostGIS로 공간 관계를 계산하고 Shapely로 검산합니다. "
            "위험도 계산에는 쓰지 않습니다."
        ),
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    parser.parse_args(argv)
    try:
        settings = GraphSettings()
    except ValidationError:
        print(
            "설정 값이 올바르지 않습니다. 환경변수(CHIGIS_*) 또는 .env 파일을 확인하세요.",
            file=sys.stderr,
        )
        return 2
    secret = settings.database_url
    try:
        document = build_document(
            settings.data_dir,
            database_url=None if secret is None else secret.get_secret_value(),
            created_at=datetime.now(UTC).date(),
        )
        write_document(settings.data_dir, document)
    except (GraphError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        print("  이전에 만든 파일이 있으면 그대로 둡니다.", file=sys.stderr)
        return 1
    for line in summary_lines(document):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())

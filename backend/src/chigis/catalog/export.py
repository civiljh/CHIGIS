"""지금의 데이터셋 수집 상태를 파일 하나로 내보낸다: `python -m chigis.catalog.export`.

원본(`data/raw`)을 올리지 않는 서버에 이 파일을 함께 올리면 `GET /api/v1/datasets`가 같은 답을 한다.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from chigis.catalog.status import STATUS_SCHEMA_VERSION, StatusFile, collected_statuses
from chigis.catalog.store import CatalogError, status_path
from chigis.config import Settings
from chigis.ingest.files import write_bytes_atomic


class ExportError(Exception):
    """상태 파일을 만들 수 없다. 메시지는 한국어다."""


def export_statuses(data_dir: Path, out: Path | None = None) -> tuple[Path, int]:
    """상태 파일을 쓰고 (경로, 데이터셋 수)를 돌려준다.

    받지 않았거나 문제가 있는 항목이 하나라도 있으면 아무것도 쓰지 않고 ExportError.
    """
    statuses = collected_statuses(data_dir)
    unready = [
        f"  {s.dataset_id}: {s.problem or '아직 받지 않았습니다.'}"
        for s in statuses
        if not s.fetched or s.problem
    ]
    if unready:
        heading = "받지 않았거나 문제가 있는 데이터셋이 있어 상태 파일을 쓰지 않았습니다."
        raise ExportError("\n".join([heading, *unready]))
    document = StatusFile(
        schema_version=STATUS_SCHEMA_VERSION,
        created_at=datetime.now(UTC).replace(microsecond=0),
        datasets=statuses,
    )
    target = out or status_path(data_dir)
    # 품질 검사 값의 키 순서가 응답에 그대로 나가므로 키를 정렬하지 않는다.
    write_bytes_atomic(target, (document.model_dump_json(indent=2) + "\n").encode("utf-8"))
    return target, len(statuses)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.catalog.export",
        add_help=False,
        description=(
            "데이터셋의 수집 상태를 파일 하나로 내보냅니다. 원본(data/raw)을 올리지 않는 "
            "서버가 이 파일로 상태를 답합니다."
        ),
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    parser.add_argument(
        "--out",
        type=Path,
        metavar="경로",
        help="쓸 파일. 생략하면 data 폴더의 catalog/status.json입니다.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = Settings()
    except ValidationError:
        print(
            "설정 값이 올바르지 않습니다. 환경변수(CHIGIS_*) 또는 .env 파일을 확인하세요.",
            file=sys.stderr,
        )
        return 2
    try:
        target, count = export_statuses(settings.data_dir, args.out)
    except (CatalogError, ExportError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"오류: 상태 파일을 쓰지 못했습니다({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"상태 파일을 썼습니다(데이터셋 {count}개): {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

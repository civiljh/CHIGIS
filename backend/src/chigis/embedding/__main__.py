"""`python -m chigis.embedding [--jobs N] [--check]`: 위성 임베딩 전이학습 비교."""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from chigis.config import REPO_ROOT, Settings
from chigis.embedding.command import check_document, run_embedding, write_outputs
from chigis.embedding.markdown import DOCUMENT_NAME as PAGE_NAME
from chigis.geo.errors import GeoError
from chigis.risk.errors import RiskError

DOCS_DIR = REPO_ROOT / "docs"
DEFAULT_JOBS = 4


def _positive(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("1 이상의 정수여야 합니다.") from None
    if number < 1:
        raise argparse.ArgumentTypeError("1 이상의 정수여야 합니다.")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.embedding",
        description=(
            "받아 둔 위성 임베딩(aef_embeddings_2021)으로 지정유산 위치를 다시 학습한 분류기를 "
            "지금 위험도와 같은 공간 블록 검증으로 견주고 data/embedding/embedding.json과 "
            f"docs/{PAGE_NAME}를 만듭니다. 위험도와 build의 결과는 바꾸지 않습니다. 몇 분 걸립니다."
        ),
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    parser.add_argument(
        "--jobs",
        type=_positive,
        default=DEFAULT_JOBS,
        metavar="N",
        help=f"작업 프로세스 수 (기본: {DEFAULT_JOBS}). 결과에는 영향이 없습니다.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="다시 계산하지 않고, 지금 문서가 결과 파일과 다르면 처음 다른 줄을 알리고 끝냅니다.",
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
    if not DOCS_DIR.is_dir():
        print(f"오류: docs 폴더가 없습니다: {DOCS_DIR}.", file=sys.stderr)
        return 1
    path = DOCS_DIR / PAGE_NAME
    try:
        if not args.check:
            document = run_embedding(
                settings.data_dir, args.jobs, lambda line: print(line, flush=True)
            )
            write_outputs(settings.data_dir, DOCS_DIR, document)
            print(f"임베딩 비교를 마쳤습니다(분석 ID {document.analysis_id}): {path}")
            return 0
        difference = check_document(settings.data_dir, DOCS_DIR)
    except (RiskError, GeoError, OSError, UnicodeDecodeError) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    if difference is not None:
        print(f"{path}이 비교 결과 파일과 다릅니다. {difference}", file=sys.stderr)
        return 1
    print(f"{path}이 비교 결과 파일과 같습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

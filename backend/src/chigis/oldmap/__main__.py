"""`python -m chigis.oldmap [--jobs N]`: 옛 지도 네 도엽에서 기호를 찾고 100m 칸의 옛 땅 쓰임을
읽어 `data/oldmap/`에 결과와 타일 두 개를 만든다."""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from chigis.config import Settings
from chigis.histmap.build import HistmapError
from chigis.oldmap.build import build_oldmap
from chigis.oldmap.errors import OldmapError
from chigis.oldmap.result import DIRNAME, DOCUMENT_NAME, LAND_TILES_NAME, SYMBOL_TILES_NAME
from chigis.oldmap.summary import summary_lines


def _jobs(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError("--jobs는 1 이상의 정수여야 합니다.")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.oldmap",
        description=(
            "받아 둔 1:50,000 지형도 원본, 자동 위치 맞춤 결과(data/georef), 분석 격자로 "
            "data/oldmap/을 만듭니다. 위험도 계산에는 쓰지 않습니다."
        ),
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    parser.add_argument(
        "--jobs",
        type=_jobs,
        default=1,
        metavar="N",
        help="도엽을 나누어 계산할 프로세스 수(기본 1, 하나에 메모리 약 1.5GB). 결과는 같습니다.",
    )
    options = parser.parse_args(argv)
    try:
        settings = Settings()
    except ValidationError:
        print(
            "설정 값이 올바르지 않습니다. 환경변수(CHIGIS_*) 또는 .env 파일을 확인하세요.",
            file=sys.stderr,
        )
        return 2
    try:
        document = build_oldmap(
            settings.data_dir, jobs=options.jobs, report=lambda line: print(line, flush=True)
        )
    except (OldmapError, HistmapError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        print("  이전에 만든 파일이 있으면 그대로 둡니다.", file=sys.stderr)
        return 1
    for line in summary_lines(document):
        print(line)
    names = ", ".join(
        f"{DIRNAME}/{name}" for name in (DOCUMENT_NAME, LAND_TILES_NAME, SYMBOL_TILES_NAME)
    )
    print(f"만든 파일: data 폴더의 {names}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""`python -m chigis.histmap`: 과거 지도 타일을 만든다."""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from chigis.config import Settings
from chigis.histmap.build import HistmapError, build_history_map


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.histmap",
        description=(
            "받아 둔 1:50,000 지형도 원본과 시 경계·분석 격자로 data/histmap/history.pmtiles와 "
            "history.json을 만듭니다. 위험도 계산에는 쓰지 않습니다."
        ),
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    parser.parse_args(argv)
    try:
        settings = Settings()
    except ValidationError:
        print(
            "설정 값이 올바르지 않습니다. 환경변수(CHIGIS_*) 또는 .env 파일을 확인하세요.",
            file=sys.stderr,
        )
        return 2
    try:
        build_history_map(settings.data_dir, report=lambda line: print(line, flush=True))
    except (HistmapError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        print("  이전에 만든 파일이 있으면 그대로 둡니다.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

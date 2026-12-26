"""`python -m chigis.georef`: 옛 지도의 자동 위치 맞춤 결과와 시험판 타일을 만든다."""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from chigis.config import Settings
from chigis.georef.build import GeorefError, build_georef
from chigis.georef.result import DIRNAME, DOCUMENT_NAME, TILES_NAME
from chigis.georef.summary import summary_lines
from chigis.histmap.build import HistmapError


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.georef",
        description=(
            "받아 둔 1:50,000 지형도 원본과 표고 자료, 시 경계·분석 격자로 "
            "data/georef/georef.json과 georef.pmtiles를 만듭니다. "
            "위험도 계산과 지도의 과거 지도에는 쓰지 않습니다."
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
        document = build_georef(settings.data_dir, report=lambda line: print(line, flush=True))
    except (GeorefError, HistmapError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        print("  이전에 만든 파일이 있으면 그대로 둡니다.", file=sys.stderr)
        return 1
    for line in summary_lines(document):
        print(line)
    print(f"만든 파일: data 폴더의 {DIRNAME}/{DOCUMENT_NAME}, {DIRNAME}/{TILES_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

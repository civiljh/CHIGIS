"""`python -m chigis.timeline`: 연도별 지수와 시가지 통계를 만든다.

자료 폴더는 `CHIGIS_DATA_DIR`(기본 저장소의 data/)이다.
"""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from chigis.catalog.store import CatalogError
from chigis.config import Settings
from chigis.geo.errors import GeoError
from chigis.risk.errors import RiskError
from chigis.timeline.command import run_timeline, write_outputs
from chigis.timeline.errors import TimelineError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.timeline",
        description=(
            "data/build의 분석과 같은 계산식으로 그해까지 지정된 유산만 남긴 연도별 지수를 만들고, "
            "시가지 자료(dlr_wsf_evolution)를 격자마다 세어 data/timeline/timeline.json과 "
            "timeline.pmtiles를 만듭니다. 위험도와 build의 결과는 바꾸지 않습니다."
        ),
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _parser().parse_args(argv)
    try:
        settings = Settings()
    except ValidationError:
        print(
            "설정 값이 올바르지 않습니다. 환경변수(CHIGIS_*) 또는 .env 파일을 확인하세요.",
            file=sys.stderr,
        )
        return 2
    try:
        document, content = run_timeline(settings.data_dir, lambda line: print(line, flush=True))
        folder = write_outputs(settings.data_dir, document, content)
    except (TimelineError, RiskError, GeoError, CatalogError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    megabytes = len(content) / 1_000_000
    print(f"연도별 결과를 만들었습니다(분석 ID {document.analysis_id}).")
    print(f"타일 {document.tiles.count}개, {megabytes:.2f}MB, {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

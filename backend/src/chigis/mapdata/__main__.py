"""`python -m chigis.mapdata`: 분석 결과를 다시 계산하지 않고 지도 자료만 다시 만든다.

`chigis build`의 지도 단계만 실행한다. 자료 폴더는 `CHIGIS_DATA_DIR`(기본 저장소의 data/)이다.
"""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from chigis.config import Settings
from chigis.geo.errors import GeoError
from chigis.pipeline import run_map_build
from chigis.risk.errors import RiskError
from chigis.risk.manifest import MANIFEST_FILE


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.mapdata",
        description=(
            "data/build의 분석 결과는 그대로 두고 지도 타일, 참고 레이어, context.gpkg와 "
            "manifest만 다시 만듭니다. 원본 파일이 분석 뒤에 바뀌었으면 멈춥니다."
        ),
        add_help=False,
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _parser().parse_args(argv)
    try:
        settings = Settings()
    except ValidationError as error:
        # 값은 비밀일 수 있어 이름만 알린다.
        names = ", ".join(f"CHIGIS_{str(e['loc'][0]).upper()}" for e in error.errors() if e["loc"])
        print(f"오류: 설정 값이 올바르지 않습니다: {names}", file=sys.stderr)
        return 2
    try:
        manifest = run_map_build(settings.data_dir, lambda line: print(line, flush=True))
    except (RiskError, GeoError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        if (settings.data_dir / "build" / MANIFEST_FILE).is_file():
            print("  이전 분석 결과는 그대로 있습니다.", file=sys.stderr)
        else:
            print("  manifest.json이 없으므로 서버는 분석 결과를 쓰지 않습니다.", file=sys.stderr)
        return 1
    print(
        f"지도 자료를 다시 만들었습니다. 분석 ID {manifest['analysis_id']}, "
        f"결과 폴더 {settings.data_dir / 'build'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

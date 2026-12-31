"""`python -m chigis.terrain`: 3D 지형 타일을 만든다.

자료 폴더는 `CHIGIS_DATA_DIR`(기본 저장소의 data/)이다.
"""

import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from chigis.catalog.store import CatalogError
from chigis.config import Settings
from chigis.terrain.command import SIZE_LIMIT_BYTES, run_terrain, write_outputs
from chigis.terrain.errors import TerrainError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m chigis.terrain",
        description=(
            "받아 둔 표고 자료(cop_dem_glo30)를 화면 좌표의 지형 타일(줌 8–12)로 바꿔 "
            "data/terrain/terrain.json과 terrain.pmtiles를 만듭니다. 위험도와 build의 결과는 "
            "바꾸지 않습니다."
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
        document, content = run_terrain(settings.data_dir, lambda line: print(line, flush=True))
        folder = write_outputs(settings.data_dir, document, content)
    except (TerrainError, CatalogError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    megabytes = len(content) / 1_000_000
    print(
        f"3D 지형 타일을 만들었습니다: 타일 {document.tiles.count}개, {megabytes:.2f}MB, {folder}"
    )
    if len(content) > SIZE_LIMIT_BYTES:
        print(f"알림: 타일 파일이 {SIZE_LIMIT_BYTES // 1_000_000}MB를 넘습니다.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

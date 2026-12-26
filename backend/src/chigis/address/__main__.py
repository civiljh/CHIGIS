"""`uv run python -m chigis.address`: 모든 주소의 자리를 만든다(한 코어로 1분 안팎)."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from chigis.address.build import AddressBuildError, build_address
from chigis.address.result import DIRNAME, DOCUMENT_NAME, AddressDocument
from chigis.config import Settings

PROG: Final = "python -m chigis.address"
_LABELS: Final = {
    "official": "출입구 좌표",
    "building": "가게가 있는 건물의 좌표",
    "estimate": "어림",
    "area": "범위만",
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        add_help=False,
        description=(
            "받아 둔 주소·상가 건물·도로 자료와 시 경계로 data/address/를 만듭니다(1분 안팎). "
            "먼저 uv run chigis fetch를 실행해야 합니다. 위험도 계산에는 쓰지 않습니다."
        ),
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    parser.add_argument(
        "--entrances",
        type=Path,
        metavar="파일",
        help="행정안전부 위치정보요약DB의 entrc_gyeongbuk.txt(또는 그것이 든 ZIP)가 있으면 "
        "출입구 좌표를 씁니다.",
    )
    return parser


def _summary(document: AddressDocument) -> list[str]:
    lines = [f"주소 {document.address_count:,}건의 자리를 만들었습니다. 근거별:"]
    for share in document.places:
        within = f" {share.within_m}m" if share.source == "estimate" else ""
        lines.append(f"  {_LABELS[share.source]}{within}: {share.count:,}건({share.percent}%)")
    if document.official:
        use = document.official
        lines.append(
            f"공식 파일: 좌표를 쓴 주소 {use.matched:,}건, 좌표를 공개하지 않는 주소 "
            f"{use.withheld:,}건, 주소 목록에 없는 줄 {use.unmatched:,}건"
        )
    return lines


def _left_over(data_dir: Path) -> str:
    """실패 뒤에 남은 결과. 표를 바꾸다가 멈추면 요약이 없어 '만들지 않음'이 된다."""
    if (data_dir / DIRNAME / DOCUMENT_NAME).exists():
        return "  이전에 만든 결과는 그대로 둡니다."
    return "  지금 쓸 수 있는 결과가 없습니다. 원인을 해결한 뒤 명령을 다시 실행하세요."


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
        document = build_address(
            settings.data_dir, entrances=args.entrances, report=lambda m: print(m, flush=True)
        )
    except (AddressBuildError, OSError) as exc:
        reason = exc.strerror or type(exc).__name__ if isinstance(exc, OSError) else str(exc)
        print(f"오류: {reason}", file=sys.stderr)
        print(_left_over(settings.data_dir), file=sys.stderr)
        return 1
    for line in _summary(document):
        print(line)
    print(f"만든 파일: data 폴더의 {DIRNAME}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())

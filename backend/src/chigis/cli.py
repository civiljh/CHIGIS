import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import uvicorn
from pydantic import ValidationError

from chigis import __version__
from chigis.compare.params import DOCUMENT_NAME
from chigis.config import PORT_MAX, PORT_MIN, REPO_ROOT, Settings
from chigis.risk.params import MAX_JOBS, UNCERTAINTY_RUNS

# `chigis serve`가 수집·분석·비교 모듈을 읽지 않도록, 명령에만 필요한 것은 그 명령 안에서 가져온다.
if TYPE_CHECKING:
    from chigis.catalog.quality import QualityCheck
    from chigis.ingest.context import DatasetOutcome, FetchContext
    from chigis.ingest.http import PoliteClient
    from chigis.ingest.runner import RunReport

APP_FACTORY: Final = "chigis.api.app:create_app"
PACKAGE_DIR: Final = Path(__file__).resolve().parent
# 모델 카드를 쓰는 폴더. 저장소 밖에 설치한 경우에는 없다. 테스트에서 바꾼다.
DOCS_DIR: Path = REPO_ROOT / "docs"

_AT_LEAST_ONE: Final = "1 이상의 정수여야 합니다."
_SETTING_HINTS: Final = {
    "port": f"{PORT_MIN}~{PORT_MAX} 사이의 정수여야 합니다.",
    "max_body_kb": _AT_LEAST_ONE,
    "max_calculations": _AT_LEAST_ONE,
    "preload": "true 또는 false여야 합니다.",
}
_DEFAULT_SETTING_HINT: Final = "값이 올바르지 않습니다."


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("포트는 정수여야 합니다.") from None
    if not PORT_MIN <= port <= PORT_MAX:
        raise argparse.ArgumentTypeError(f"포트는 {PORT_MIN}~{PORT_MAX} 사이여야 합니다.")
    return port


def _positive(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("1 이상의 정수여야 합니다.") from None
    if number < 1:
        raise argparse.ArgumentTypeError("1 이상의 정수여야 합니다.")
    return number


def _report_invalid_settings(exc: ValidationError) -> None:
    lines = ["설정 값이 올바르지 않습니다. 환경변수(CHIGIS_*) 또는 .env 파일을 확인하세요."]
    for error in exc.errors():
        field = str(error["loc"][0]) if error["loc"] else "?"
        hint = _SETTING_HINTS.get(field, _DEFAULT_SETTING_HINT)
        lines.append(f"  - CHIGIS_{field.upper()}: {hint}")
    print("\n".join(lines), file=sys.stderr)


def _serve(args: argparse.Namespace) -> int:
    # 명령행에서 준 값만 설정을 덮어쓴다. 나머지는 환경변수와 .env, 기본값을 따른다.
    overrides: dict[str, Any] = {
        name: value for name in ("host", "port") if (value := getattr(args, name)) is not None
    }
    try:
        settings = Settings(**overrides)
    except ValidationError as exc:
        _report_invalid_settings(exc)
        return 2
    uvicorn.run(
        APP_FACTORY,
        factory=True,
        host=settings.host,
        port=settings.port,
        reload=args.reload,
        # 기본값(현재 폴더 전체)은 화면 빌드 폴더까지 훑어서 /mnt/c에서 매우 느리다.
        reload_dirs=[str(PACKAGE_DIR)] if args.reload else None,
    )
    return 0


def _new_client() -> "PoliteClient":
    from chigis.ingest.http import PoliteClient

    return PoliteClient()


# 시험에서 가짜 전송 계층을 끼운 요청기로 바꿀 수 있게 모듈 값으로 둔다.
CLIENT_FACTORY: Callable[[], "PoliteClient"] = _new_client


def run_fetch(context: "FetchContext", only: list[str] | None) -> "RunReport":
    from chigis.ingest import runner

    return runner.run_fetch(context, only)


_STATE_TEXT: Final = {
    "fetched": "서버에서 받음",
    "rebuilt": "저장된 원본으로 다시 만듦",
    "skipped": "이미 받아 둠",
}
# record_count의 단위가 '건'이 아닌 데이터셋
_UNITS: Final = {
    "cop_dem_glo30": "화소",
    "esa_worldcover_2021": "화소",
    "aef_embeddings_2021": "화소",
    "dlr_wsf_evolution": "화소",
    "literature_papers": "편",
}


def _describe_outcome(outcome: "DatasetOutcome") -> list[str]:
    quality = outcome.quality_summary
    state = _STATE_TEXT[outcome.state]
    if outcome.state != "fetched" and not outcome.requests:
        state += "(요청 없음)"
    unit = _UNITS.get(outcome.dataset_id, "건")
    lines = [
        f"- {outcome.dataset_id}: {state}, {outcome.record_count}{unit} "
        f"(품질 검사: 통과 {quality.get('pass', 0)} · 경고 {quality.get('warn', 0)} · "
        f"실패 {quality.get('fail', 0)})"
    ]
    lines.extend(f"    {note}" for note in outcome.attention)
    return lines


def _describe_failed_checks(checks: list["QualityCheck"]) -> list[str]:
    return [f"    [{c.status}] {c.check_id}: {c.message}" for c in checks if c.status != "pass"]


def _finish_fetch(report: "RunReport") -> int:
    from chigis.ingest.errors import QualityFailedError, SourceRefusedError

    if report.outcomes:
        print("수집 결과:")
        for outcome in report.outcomes:
            print("\n".join(_describe_outcome(outcome)))
    error = report.error
    if error is None:
        print(f"요청 {report.requests}건, 새로 저장한 파일 {report.saved_files}건.")
        return 0
    if isinstance(error, SourceRefusedError):
        print(
            f"{error.label} 서버가 요청을 거부해 멈췄습니다. 받은 {error.saved_count}건은 "
            "저장했습니다. 30분 이상 지난 뒤 같은 명령을 다시 실행하면 이어서 받습니다.",
            file=sys.stderr,
        )
        print(f"  사유: {error.reason}. 다시 요청하지 않고 멈췄습니다.", file=sys.stderr)
        return 2
    print(f"오류: {report.failed_dataset} 수집에 실패했습니다. {error}", file=sys.stderr)
    if isinstance(error, QualityFailedError):
        print("\n".join(_describe_failed_checks(error.checks)), file=sys.stderr)
        print("  새 결과는 저장하지 않았습니다(이전 결과는 그대로입니다).", file=sys.stderr)
    if report.not_run:
        print(f"  시도하지 못한 데이터셋: {', '.join(report.not_run)}", file=sys.stderr)
    return 1


def _fetch(args: argparse.Namespace) -> int:
    from chigis.ingest.context import ConsoleReporter, FetchContext
    from chigis.ingest.runner import UnknownDatasetError, select_specs

    try:
        settings = Settings()
    except ValidationError as exc:
        _report_invalid_settings(exc)
        return 2
    try:
        select_specs(args.only)
    except UnknownDatasetError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    with CLIENT_FACTORY() as client:
        context = FetchContext(
            data_dir=settings.data_dir,
            client=client,
            reporter=ConsoleReporter(),
            tool_version=__version__,
            force=args.force,
        )
        report = run_fetch(context, args.only)
    return _finish_fetch(report)


# `check-updates`의 끝내는 코드. 2는 서버가 거부했다는 뜻이라 설정 오류도 1로 끝낸다.
_CHECK_FAILED: Final = 1
_CHECK_REFUSED: Final = 2
_CHECK_CHANGED: Final = 3


def _check_updates(args: argparse.Namespace) -> int:
    from chigis.ingest.context import ConsoleReporter
    from chigis.ingest.errors import (
        IngestError,
        InvalidDownloadError,
        PrerequisiteError,
        QualityFailedError,
        SourceRefusedError,
    )
    from chigis.ingest.refresh import check_updates
    from chigis.ingest.refresh_report import describe

    try:
        settings = Settings()
    except ValidationError as exc:
        _report_invalid_settings(exc)
        return _CHECK_FAILED
    with CLIENT_FACTORY() as client:
        try:
            outcome = check_updates(
                settings.data_dir, client, ConsoleReporter(), __version__, again=args.again
            )
        except SourceRefusedError as error:
            print(
                f"{error.label} 서버가 요청을 거부해 멈췄습니다(사유: {error.reason}). 다시 "
                "요청하지 않았고 저장해 둔 자료는 그대로입니다. 30분 이상 지난 뒤 `chigis "
                "check-updates --again`으로 다시 확인하세요.",
                file=sys.stderr,
            )
            return _CHECK_REFUSED
        except PrerequisiteError as error:
            print(f"오류: 먼저 chigis fetch를 실행하세요. {error}", file=sys.stderr)
            return _CHECK_FAILED
        except (InvalidDownloadError, QualityFailedError) as error:
            print(f"받은 자료를 믿을 수 없어 비교하지 않았습니다. {error}", file=sys.stderr)
            if isinstance(error, QualityFailedError):
                print("\n".join(_describe_failed_checks(error.checks)), file=sys.stderr)
            return _CHECK_FAILED
        except (IngestError, OSError) as error:
            print(f"오류: 확인하지 못했습니다. {error}", file=sys.stderr)
            return _CHECK_FAILED
    print("\n".join(describe(outcome, settings.data_dir)))
    return _CHECK_CHANGED if outcome.record.changed else 0


def _build(args: argparse.Namespace) -> int:
    from chigis.geo.errors import GeoError
    from chigis.pipeline import run_build
    from chigis.risk.analysis import RiskOptions
    from chigis.risk.errors import RiskError
    from chigis.risk.manifest import MANIFEST_FILE

    try:
        settings = Settings()
    except ValidationError as exc:
        _report_invalid_settings(exc)
        return 2
    options = RiskOptions(uncertainty_runs=args.uncertainty_runs, validate=not args.skip_validation)
    try:
        manifest = run_build(settings.data_dir, options, lambda line: print(line, flush=True))
    except (RiskError, GeoError, OSError) as error:
        print(f"오류: {error}", file=sys.stderr)
        # 원본 파일이 없어 멈추면 이전 manifest가 남고, 산출물을 바꾸기 시작했으면 지워져 있다.
        if (settings.data_dir / "build" / MANIFEST_FILE).is_file():
            print("  이전 분석 결과는 그대로 있습니다.", file=sys.stderr)
        else:
            print("  manifest.json이 없으므로 서버는 분석 결과를 쓰지 않습니다.", file=sys.stderr)
        return 1
    print(
        f"분석을 마쳤습니다. 분석 ID {manifest['analysis_id']}, "
        f"격자 {manifest['cell_count']:,}개, 결과 폴더 {settings.data_dir / 'build'}"
    )
    return 0


def _docs_dir_missing() -> bool:
    """문서를 쓰는 폴더가 없으면 알리고 True."""
    if DOCS_DIR.is_dir():
        return False
    print(
        f"오류: docs 폴더가 없습니다: {DOCS_DIR}. 저장소를 내려받은 곳의 backend 폴더에서 "
        "실행하세요.",
        file=sys.stderr,
    )
    return True


def _model_card(args: argparse.Namespace) -> int:
    from chigis.risk.errors import RiskError
    from chigis.risk.model_card import (
        CARD_NAME,
        first_difference,
        load_card_sources,
        render_model_card,
    )
    from chigis.risk.outputs import write_files

    try:
        settings = Settings()
    except ValidationError as exc:
        _report_invalid_settings(exc)
        return 2
    if _docs_dir_missing():
        return 1
    path = DOCS_DIR / CARD_NAME
    try:
        sources = load_card_sources(settings.data_dir)
        card = render_model_card(sources)
        if not args.check:
            write_files(DOCS_DIR, {CARD_NAME: card.encode("utf-8")})
            analysis = sources.manifest["analysis_id"]
            print(f"모델 카드를 만들었습니다(분석 ID {analysis}): {path}")
            return 0
        if not path.is_file():
            print(f"{path}이 없습니다. `chigis model-card`로 만드세요.", file=sys.stderr)
            return 1
        difference = first_difference(path.read_text(encoding="utf-8"), card)
    except (RiskError, OSError, UnicodeDecodeError) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    if difference is not None:
        print(f"{path}이 지금 분석 결과와 다릅니다. {difference}", file=sys.stderr)
        return 1
    print(f"{path}이 지금 분석 결과와 같습니다.")
    return 0


def _compare_models(args: argparse.Namespace) -> int:
    from chigis.compare.command import check_document, compare_models
    from chigis.geo.errors import GeoError
    from chigis.risk.errors import RiskError

    try:
        settings = Settings()
    except ValidationError as exc:
        _report_invalid_settings(exc)
        return 2
    if _docs_dir_missing():
        return 1
    path = DOCS_DIR / DOCUMENT_NAME
    try:
        if not args.check:
            document = compare_models(
                settings.data_dir, DOCS_DIR, args.jobs, lambda line: print(line, flush=True)
            )
            print(f"모델 비교를 마쳤습니다(분석 ID {document['analysis_id']}): {path}")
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


COMMANDS: Final[dict[str, Callable[[argparse.Namespace], int]]] = {
    "serve": _serve,
    "fetch": _fetch,
    "check-updates": _check_updates,
    "build": _build,
    "model-card": _model_card,
    "compare-models": _compare_models,
}


def build_parser() -> argparse.ArgumentParser:
    # argparse의 기본 도움말 문구는 영어이므로 -h/--help를 직접 정의한다.
    parser = argparse.ArgumentParser(
        prog="chigis", description="CHIGIS 명령행 도구", add_help=False
    )
    parser.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="<명령>")

    serve = subparsers.add_parser(
        "serve",
        help="서버를 실행합니다.",
        description="API와 정적 화면을 제공하는 서버를 실행합니다.",
        add_help=False,
    )
    serve.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    serve.add_argument("--host", help="서버 주소 (기본: CHIGIS_HOST 또는 127.0.0.1)")
    serve.add_argument(
        "--port", type=_port, help=f"서버 포트, {PORT_MIN}~{PORT_MAX} (기본: CHIGIS_PORT 또는 8000)"
    )
    serve.add_argument(
        "--reload", action="store_true", help="소스 변경 시 서버를 다시 시작합니다. (개발용)"
    )

    fetch = subparsers.add_parser(
        "fetch",
        help="공공 데이터를 받아 검증하고 data/raw에 저장합니다.",
        description=(
            "공공 데이터를 받아 검증하고 출처 기록과 함께 data/raw에 저장합니다. 행정경계·하천은 "
            "저장소의 OpenStreetMap 스냅샷으로 만들고, 표고·토지피복은 공개 저장소에서 필요한 "
            "범위만 읽습니다. 국가유산청 "
            "서버에는 한 번에 하나씩, 1.5초 이상 간격으로만 요청하며, 서버가 거부하면 즉시 "
            "멈춥니다. 이미 받은 파일은 다시 요청하지 않으므로 중단되었다면 같은 명령을 다시 "
            "실행하면 이어서 받습니다."
        ),
        add_help=False,
    )
    fetch.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    fetch.add_argument(
        "--only",
        nargs="+",
        metavar="DATASET_ID",
        help="지정한 데이터셋만 받습니다. (기본: 선택 자료를 뺀 전체)",
    )
    fetch.add_argument(
        "--force",
        action="store_true",
        help=(
            "이미 받은 국가유산 경계·목록, OSM(Overpass API), 표고·토지피복도 서버에서 다시 "
            "받습니다. 국가유산 상세 응답 파일은 유지합니다."
        ),
    )

    updates = subparsers.add_parser(
        "check-updates",
        help="국가유산 공공 자료가 바뀌었는지 확인합니다.",
        description=(
            "지정·보호구역 경계 ZIP과 국가유산 목록을 data/updates에 새로 받아 data/raw에 받아 "
            "둔 자료와 견주고 무엇이 달라졌는지 알립니다. 저장해 둔 자료와 분석은 바꾸지 "
            "않습니다. 마지막 확인에서 20시간이 지나지 않았으면 요청하지 않고 지난 결과를 "
            "보입니다. 끝내는 코드: 0 바뀐 것 없음, 3 바뀐 것 있음, 2 서버가 거부함, "
            "1 그 밖의 오류."
        ),
        add_help=False,
    )
    updates.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    updates.add_argument(
        "--again",
        action="store_true",
        help="20시간이 지나지 않았어도 서버에 다시 확인합니다.",
    )

    build = subparsers.add_parser(
        "build",
        help="받은 자료로 분석 결과를 만듭니다.",
        description=(
            "data/raw의 자료로 격자 피처, 위험도·신뢰도·불확실성, 공간 블록 검증, 지도 자료, "
            "manifest를 차례로 만들어 data/build에 저장합니다. 중간에 실패하면 manifest를 남기지 "
            "않습니다. 몇 분 걸립니다."
        ),
        add_help=False,
    )
    build.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    build.add_argument(
        "--skip-validation",
        action="store_true",
        help="공간 블록 검증을 건너뜁니다. 이전 validation.json은 지웁니다.",
    )
    build.add_argument(
        "--uncertainty-runs",
        type=_positive,
        default=UNCERTAINTY_RUNS,
        metavar="N",
        help=f"불확실성 반복 횟수 (기본: {UNCERTAINTY_RUNS}). 결과의 분석 ID에 들어갑니다.",
    )

    model_card = subparsers.add_parser(
        "model-card",
        help="분석 결과로 모델 카드(docs/MODEL_CARD.md)를 만듭니다.",
        description=(
            "data/build의 risk_model.json, validation.json, manifest.json, features.json과 데이터 "
            "카탈로그의 제목을 읽어 docs/MODEL_CARD.md를 만듭니다."
        ),
        add_help=False,
    )
    model_card.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    model_card.add_argument(
        "--check",
        action="store_true",
        help="파일을 바꾸지 않고, 지금 문서가 분석 결과와 다르면 처음 다른 줄을 알리고 끝냅니다.",
    )

    compare = subparsers.add_parser(
        "compare-models",
        help="지금 위험도와 기계학습 모델을 같은 검증으로 견줍니다.",
        description=(
            "data/build의 결과와 data/raw를 읽어, 환경 유사도를 랜덤 포레스트·XGBoost·두 모델의 "
            "평균으로 바꾼 값을 지금 위험도와 같은 공간 블록 검증으로 견주고 "
            "data/build/model_comparison.json과 docs/MODEL_COMPARISON.md를 만듭니다. 위험도와 "
            "build의 결과는 바꾸지 않습니다. 몇 분 걸립니다."
        ),
        add_help=False,
    )
    compare.add_argument("-h", "--help", action="help", help="도움말을 표시하고 종료합니다.")
    compare.add_argument(
        "--jobs",
        type=_positive,
        default=MAX_JOBS,
        metavar="N",
        help=f"작업 프로세스 수 (기본: {MAX_JOBS}). 결과에는 영향이 없습니다.",
    )
    compare.add_argument(
        "--check",
        action="store_true",
        help="다시 계산하지 않고, 지금 문서가 결과 파일과 다르면 처음 다른 줄을 알리고 끝냅니다.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else list(argv)
    try:
        args = build_parser().parse_args(arguments)
    except SystemExit as exit_request:
        # check-updates의 2는 "서버가 거부함"이다. 잘못 적은 선택 항목은 그 밖의 오류로 끝낸다.
        if exit_request.code == 2 and arguments[:1] == ["check-updates"]:
            return _CHECK_FAILED
        raise
    return COMMANDS[args.command](args)

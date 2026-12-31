"""등록된 데이터셋을 순서대로 수집한다. 하나라도 실패하면 거기서 멈춘다."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from chigis import region
from chigis.ingest.context import DatasetOutcome, FetchContext
from chigis.ingest.errors import FetchError, IngestError, SourceRefusedError
from chigis.ingest.registry import REGISTRY, IngestSpec


class UnknownDatasetError(IngestError):
    """수집 방법이 등록되지 않은 데이터셋을 지정했다."""


@dataclass
class RunReport:
    outcomes: list[DatasetOutcome] = field(default_factory=list)
    error: IngestError | None = None
    failed_dataset: str | None = None
    not_run: list[str] = field(default_factory=list)
    """오류로 멈춘 탓에 시도하지 못한 데이터셋."""
    saved_files: int = 0
    requests: int = 0


def select_specs(only: Sequence[str] | None) -> list[IngestSpec]:
    """`only`가 없으면 선택 항목을 뺀 전부. 있으면 그 데이터셋만 등록 순서대로(중복은 한 번만)."""
    if not only:
        return [spec for spec in REGISTRY if not spec.optional]
    known = {spec.dataset_id for spec in REGISTRY}
    unknown = sorted(set(only) - known)
    if unknown:
        raise UnknownDatasetError(
            f"수집 방법이 없는 데이터셋입니다: {', '.join(unknown)} "
            f"(수집 가능: {', '.join(spec.dataset_id for spec in REGISTRY)})"
        )
    wanted = set(only)
    return [spec for spec in REGISTRY if spec.dataset_id in wanted]


def run_fetch(ctx: FetchContext, only: Sequence[str] | None = None) -> RunReport:
    specs = select_specs(only)
    report = RunReport()
    requests_before = ctx.client.request_count
    for position, spec in enumerate(specs):
        try:
            report.outcomes.append(spec.fetch(ctx))
        except IngestError as exc:
            report.error = exc
        except region.RegionError as exc:
            report.error = IngestError(str(exc))
        except OSError as exc:
            report.error = FetchError(
                f"파일을 저장하거나 읽을 수 없습니다({type(exc).__name__}: {exc.strerror or exc})."
            )
        if report.error is not None:
            report.failed_dataset = spec.dataset_id
            report.not_run = [later.dataset_id for later in specs[position + 1 :]]
            break
    report.saved_files = ctx.stats.saved_files
    report.requests = ctx.client.request_count - requests_before
    if isinstance(report.error, SourceRefusedError):
        report.error.saved_count = report.saved_files
    return report

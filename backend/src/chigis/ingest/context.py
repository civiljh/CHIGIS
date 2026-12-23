"""수집 한 번의 실행에 필요한 것들. 데이터셋별 수집 함수가 공통으로 받는다."""

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from chigis.catalog.manifest import MANIFEST_FILENAME, Manifest, ManifestError, read_manifest
from chigis.catalog.quality import QualityCheck, summarize
from chigis.catalog.store import raw_dir
from chigis.ingest.http import PoliteClient


class Reporter(Protocol):
    """진행 상황을 사용자에게 알린다. 문구는 한국어다."""

    def info(self, message: str) -> None: ...

    def warn(self, message: str) -> None: ...


class SilentReporter:
    def info(self, message: str) -> None:
        pass

    def warn(self, message: str) -> None:
        pass


class ConsoleReporter:
    """진행 상황은 표준 출력, 경고는 표준 오류로 즉시 내보낸다(수집은 몇 분 걸릴 수 있다)."""

    def info(self, message: str) -> None:
        print(message, flush=True)

    def warn(self, message: str) -> None:
        print(f"경고: {message}", file=sys.stderr, flush=True)


@dataclass
class FetchStats:
    saved_files: int = 0
    """이 실행에서 새로 받아 저장한 파일 수."""


@dataclass(frozen=True)
class FetchContext:
    data_dir: Path
    client: PoliteClient
    reporter: Reporter
    tool_version: str
    force: bool = False
    stats: FetchStats = field(default_factory=FetchStats)

    def raw_dir(self, dataset_id: str) -> Path:
        return raw_dir(self.data_dir, dataset_id)

    def previous_manifest(self, dataset_id: str) -> Manifest | None:
        """이전 수집 기록. 없거나 읽을 수 없으면 None이며, 읽을 수 없으면 경고를 남긴다."""
        try:
            return read_manifest(self.raw_dir(dataset_id) / MANIFEST_FILENAME)
        except ManifestError as exc:
            self.reporter.warn(f"이전 수집 기록을 쓸 수 없어 새로 만듭니다: {exc}")
            return None


@dataclass(frozen=True)
class DatasetOutcome:
    dataset_id: str
    state: Literal["fetched", "rebuilt", "skipped"]
    """fetched: 서버에서 받음, rebuilt: 저장된 원본으로 다시 만듦, skipped: 이미 받아 둠."""
    record_count: int
    quality_summary: dict[str, int]
    attention: tuple[str, ...] = ()
    """통과하지 못한 품질 검사(경고·실패)의 한 줄 설명."""
    requests: int = 0


def make_outcome(
    dataset_id: str,
    state: Literal["fetched", "rebuilt", "skipped"],
    record_count: int,
    checks: list[QualityCheck],
    *,
    requests: int = 0,
) -> DatasetOutcome:
    return DatasetOutcome(
        dataset_id=dataset_id,
        state=state,
        record_count=record_count,
        quality_summary=summarize(checks),
        attention=tuple(
            f"[{check.status}] {check.check_id}: {check.message}"
            for check in checks
            if check.status != "pass"
        ),
        requests=requests,
    )

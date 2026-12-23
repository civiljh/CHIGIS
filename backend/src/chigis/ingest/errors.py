"""수집 중 발생하는 오류. 메시지는 사용자에게 그대로 보여 줄 수 있는 한국어다."""

from chigis.catalog.quality import QualityCheck


class IngestError(Exception):
    """수집을 계속할 수 없는 오류의 공통 부모."""


class SourceRefusedError(IngestError):
    """서버가 요청을 거부했다(연결 거부, 403, 429 등). 다시 시도하지 않고 즉시 멈춘다."""

    def __init__(self, host: str, reason: str, *, label: str | None = None) -> None:
        self.host = host
        self.reason = reason
        self.label = label or host
        # 이 실행에서 저장한 파일 수. 실행기가 채워서 안내 문구에 쓴다.
        self.saved_count = 0
        super().__init__(f"{self.label} 서버가 요청을 거부했습니다({reason}).")


class FetchError(IngestError):
    """요청이 실패했다(시간 초과, 서버 오류, 예상하지 못한 응답 상태 등)."""


class InvalidDownloadError(IngestError):
    """받은 내용이 올바르지 않다(형식, 크기, 경로, 코드 불일치 등). 저장하지 않는다."""


class PrerequisiteError(IngestError):
    """먼저 받아야 하는 자료가 없다."""


class SnapshotError(IngestError):
    """저장소에 둔 스냅샷이 없거나 올바르지 않다."""


class QualityFailedError(IngestError):
    """품질 검사에 실패해 새 결과를 저장하지 않았다."""

    def __init__(self, dataset_id: str, checks: list[QualityCheck]) -> None:
        self.dataset_id = dataset_id
        self.checks = checks
        failed = [check.check_id for check in checks if check.status == "fail"]
        super().__init__(f"{dataset_id}: 품질 검사 실패({', '.join(failed)})")

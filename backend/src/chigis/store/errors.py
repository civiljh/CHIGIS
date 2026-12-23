"""저장소가 내는 오류. HTTP 상태와 사용자에게 보여 줄 문구는 `chigis.api`가 정한다.

메시지에는 사용자가 조회한 위치나 ID를 담지 않는다. 로그에 옮겨질 수 있기 때문이다.
"""


class DataNotReadyError(Exception):
    """분석 결과가 없거나 그대로 쓸 수 없다. 원인은 저장소가 로그에 남긴다.

    `transient`는 파일 잠금처럼 파일이 바뀌지 않아도 다음에 성공할 수 있는 실패다.
    """

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


class CellNotFoundError(Exception):
    """그런 ID의 격자가 없다."""


class WaterCellError(Exception):
    """수면이라 분석하지 않은 격자다."""


class OutsideStudyAreaError(Exception):
    """분석 격자(수면 격자 포함) 밖의 위치다."""

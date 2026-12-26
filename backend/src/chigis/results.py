"""후속 기능(자동 위치 맞춤·관계 그래프·옛 지도 읽기·사전학습 모델)이 함께 쓰는 결과 파일 읽기.

각 기능의 명령이 `data/<이름>/<이름>.json`을 만들고 서버는 읽기만 한다. 파일이 없으면 아직 만들지
않은 것이고, 있는데 읽을 수 없거나 형식이 다르면 감추지 않고 오류로 알린다. 서버의 파일 경로는
응답에도 로그에도 남기지 않는다.
"""

import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from chigis.errors import AppError, ErrorResponse

logger = logging.getLogger(__name__)

# (크기, 수정 시각 ns)
type _Stamp = tuple[int, int]


class ResultUnavailableError(Exception):
    """결과 파일은 있지만 그대로 쓸 수 없다. 원인은 저장소가 로그에 남긴다."""


class ResultResponse[T: BaseModel](BaseModel):
    """결과 주소의 공통 응답 틀. 아직 만들지 않았으면 available=false, result=null이다."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    available: bool
    result: T | None


@dataclass(frozen=True)
class _Cached[T]:
    stamp: _Stamp
    document: T | None
    problem: str | None


class ResultStore[T: BaseModel]:
    """결과 JSON 하나를 읽기 전용으로 내준다. 크기나 수정 시각이 바뀌면 다시 읽는다."""

    def __init__(self, path: Path, model: type[T], label: str) -> None:
        self._path = path
        self._model = model
        self._label = label
        self._lock = threading.Lock()
        self._cached: _Cached[T] | None = None
        self._logged: tuple[_Stamp | None, str] | None = None

    def current(self) -> T | None:
        """지금 파일의 내용. 파일이 없으면 None, 쓸 수 없으면 `ResultUnavailableError`."""
        with self._lock:
            stamp: _Stamp | None = None
            try:
                # 읽기 전에 잰다. 뒤에 재면 그 사이에 바뀐 파일의 옛 내용을 새 시각으로 기억한다.
                status = self._path.stat()
                stamp = (status.st_size, status.st_mtime_ns)
                cached = self._cached
                if cached is None or cached.stamp != stamp:
                    cached = self._parse(stamp, self._path.read_bytes())
                    self._cached = cached
            except FileNotFoundError:
                self._cached = None
                self._logged = None
                return None
            except OSError as error:
                # 권한처럼 크기와 수정 시각이 그대로인 채 풀리는 원인이 있어 기억하지 않는다.
                self._cached = None
                reason = error.strerror or type(error).__name__
                problem = f"{self._path.name}을 읽지 못했습니다: {reason}"
                self._report(stamp, problem)
                # str(error)에는 서버의 파일 경로가 있으므로 원인을 잇지 않는다.
                raise ResultUnavailableError(problem) from None
            if cached.problem is not None:
                self._report(cached.stamp, cached.problem)
                raise ResultUnavailableError(cached.problem)
            self._logged = None
            return cached.document

    def _parse(self, stamp: _Stamp, content: bytes) -> _Cached[T]:
        try:
            return _Cached(stamp, self._model.model_validate_json(content), None)
        except ValidationError as error:
            fields = sorted({".".join(map(str, e["loc"])) or "(전체)" for e in error.errors()})
            problem = f"{self._path.name}의 형식이 올바르지 않습니다(항목: {', '.join(fields[:5])})"
            return _Cached(stamp, None, problem)

    def _report(self, stamp: _Stamp | None, problem: str) -> None:
        """같은 파일의 같은 원인은 한 번만 적는다."""
        if self._logged != (stamp, problem):
            logger.error("%s 결과를 사용할 수 없습니다: %s", self._label, problem)
            self._logged = (stamp, problem)


def read_result[T: BaseModel](store: ResultStore[T], unavailable_message: str) -> T | None:
    """라우터용. 쓸 수 없는 결과는 503 `data_not_ready`로 바꾼다."""
    try:
        return store.current()
    except ResultUnavailableError:
        # 원인은 저장소가 로그에 남긴다.
        raise AppError("data_not_ready", unavailable_message, 503) from None


def unavailable_responses(message: str) -> dict[int | str, dict[str, Any]]:
    """OpenAPI에 적는 503."""
    return {503: {"model": ErrorResponse, "description": message}}

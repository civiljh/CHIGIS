"""조회한 위치가 서버 로그에 남지 않게 한다.

- uvicorn 접근 로그: `/api` 요청의 질의 문자열(좌표)과 `/api/v1/cells/` 뒤의 격자 ID를 가린다.
- 위치를 다루는 요청의 예상하지 못한 오류: 메시지에 좌표가 들어 있을 수 있어 종류와 코드
  위치만 기록한다.
"""

import logging
import re
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

from chigis.errors import INTERNAL_ERROR_MESSAGE, AppError

logger = logging.getLogger(__name__)

ACCESS_LOGGER_NAME: Final = "uvicorn.access"
MASK: Final = "<가림>"

_REPEATED_SLASHES: Final = re.compile(r"/{2,}")
_CELLS_PREFIX: Final = "/api/v1/cells/"


def redact_location(target: str) -> str:
    """접근 로그에 적는 요청 대상(경로와 질의)에서 위치를 가린다."""
    path, _, _ = target.partition("?")
    normalized = _REPEATED_SLASHES.sub("/", path)
    if not normalized.casefold().startswith("/api/"):
        return target
    if not normalized.casefold().startswith(_CELLS_PREFIX):
        return path
    tail = normalized[len(_CELLS_PREFIX) :]
    if tail in ("", "at"):
        return path
    return normalized[: len(_CELLS_PREFIX)] + MASK


class AccessLogPrivacyFilter(logging.Filter):
    """uvicorn 접근 로그의 `(client, method, target, http_version, status)`를 고쳐 쓴다."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            record.args = (args[0], args[1], redact_location(args[2]), args[3], args[4])
        return True


_ACCESS_FILTER: Final = AccessLogPrivacyFilter()


def install_access_log_privacy() -> None:
    """접근 로그에 필터를 붙인다. 여러 번 불러도 하나만 붙는다."""
    logging.getLogger(ACCESS_LOGGER_NAME).addFilter(_ACCESS_FILTER)


@contextmanager
def private_errors(label: str) -> Iterator[None]:
    """위치가 담긴 요청의 예상하지 못한 오류는 종류와 코드 위치만 남기고 500으로 바꾼다."""
    try:
        yield
    except AppError:
        raise
    except Exception as error:
        frames = "".join(traceback.format_list(traceback.extract_tb(error.__traceback__)))
        logger.error("%s 처리 중 예상하지 못한 오류: %s\n%s", label, type(error).__name__, frames)
        raise AppError("internal_error", INTERNAL_ERROR_MESSAGE, 500) from None

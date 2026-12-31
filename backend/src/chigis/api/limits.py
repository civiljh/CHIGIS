"""공개 서버를 지키는 요청 제한: 본문의 크기와 함께 도는 계산의 수.

`LanguageMiddleware` 안쪽에 두어 오류 문장이 다른 응답처럼 `Accept-Language`를 따른다(ADR-0014).
본문과 좌표는 기록하지 않는다.
"""

from typing import Final

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from chigis.api.paths import API_V1_PREFIX
from chigis.errors import error_response

CALCULATION_PATHS: Final = frozenset(
    {
        f"{API_V1_PREFIX}/zones/analyze",
        f"{API_V1_PREFIX}/georef/fit",
        f"{API_V1_PREFIX}/alternatives/analyze",
    }
)
RETRY_AFTER_SECONDS: Final = 5
TOO_LARGE_MESSAGE: Final = "보낸 내용이 너무 큽니다. {kb}KB 이하로 줄여 주세요."
TOO_BUSY_MESSAGE: Final = "지금 다른 분석을 처리하고 있습니다. 잠시 뒤 다시 시도해 주세요."


class _TooLargeError(Exception):
    pass


def _declared_length(scope: Scope) -> int:
    """`Content-Length`. 없거나 수가 아니면 0이며, 그때는 받는 바이트를 세어 막는다."""
    for name, value in scope["headers"]:
        if name == b"content-length":
            return int(value) if value.isdigit() else 0
    return 0


async def _read_body(receive: Receive, limit: int) -> bytes | None:
    """본문을 모은다. 다 받기 전에 연결이 끊기면 None, `limit`를 넘으면 읽기를 멈춘다."""
    body = bytearray()
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return None
        body += message.get("body", b"")
        if len(body) > limit:
            raise _TooLargeError
        if not message.get("more_body", False):
            return bytes(body)


def _replay(body: bytes, receive: Receive) -> Receive:
    """모은 본문을 한 번 내주고, 그다음부터는 원래의 `receive`를 쓴다."""
    pending: list[Message] = [{"type": "http.request", "body": body, "more_body": False}]

    async def replayed() -> Message:
        return pending.pop() if pending else await receive()

    return replayed


class LimitsMiddleware:
    def __init__(self, app: ASGIApp, *, max_body_kb: int, max_calculations: int) -> None:
        self.app = app
        self._max_body_kb = max_body_kb
        self._max_calculations = max_calculations
        # 늘리고 줄이는 일은 모두 이벤트 루프에서 await 없이 해 잠금이 필요 없다.
        self._running = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._max_body_kb * 1024
        try:
            if _declared_length(scope) > limit:
                raise _TooLargeError
            body = await _read_body(receive, limit)
        except _TooLargeError:
            await self._reject_large(scope, receive, send)
            return
        if body is not None:
            await self._run(scope, _replay(body, receive), send)

    async def _run(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["method"] != "POST" or scope["path"] not in CALCULATION_PATHS:
            await self.app(scope, receive, send)
            return
        # 본문을 다 받은 뒤에 자리를 잡는다. 느리게 올리는 요청이 자리를 쥐지 못한다.
        if self._running >= self._max_calculations:
            await self._reject_busy(scope, receive, send)
            return
        self._running += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self._running -= 1

    async def _reject_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        message = TOO_LARGE_MESSAGE.format(kb=self._max_body_kb)
        # 남은 본문을 읽지 않으므로 이 연결은 다시 쓰지 않는다.
        headers = {"Connection": "close"}
        response = error_response(413, "request_too_large", message, headers=headers)
        await response(scope, receive, send)

    async def _reject_busy(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = {"Retry-After": str(RETRY_AFTER_SECONDS)}
        response = error_response(429, "too_many_requests", TOO_BUSY_MESSAGE, headers=headers)
        await response(scope, receive, send)

"""`/api/v1/`의 JSON 응답에 `Accept-Language`를 적용하는 ASGI 미들웨어 (ADR-0014).

타일, 정적 파일, OpenAPI는 건드리지 않는다. `/api/v1/`의 JSON 응답에는 `Vary`와
`Content-Language`를 붙이고, 영어를 먼저 원하면 `rules`의 자리를 영어로 옮긴다. 옮기다 실패하면
요청을 실패시키지 않고 한국어 원문을 그대로 보낸다. 처리하지 못한 예외의 500은 이 미들웨어 밖에서
나가므로 `chigis.errors`가 언어를 고른다.
"""

import json
import logging
import traceback

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from chigis.i18n.language import Language, is_translated_path, language_of
from chigis.i18n.rules import Rules, apply_rules, rules_for

logger = logging.getLogger(__name__)


def translate_body(body: bytes, name: str, rules: Rules) -> bytes | None:
    """응답 본문을 영어로 옮긴다. 실패하면 None.

    로그에는 응답의 종류, 오류의 종류, 코드 위치만 남긴다. 내용에는 사용자가 보낸 이름이나 위치가
    들어 있을 수 있다.
    """
    try:
        document = json.loads(body)
        apply_rules(document, name, rules)
        text = json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return text.encode("utf-8")
    except Exception as error:
        frames = "".join(traceback.format_list(traceback.extract_tb(error.__traceback__)))
        logger.error(
            "%s 응답을 영어로 옮기지 못해 한국어로 보냅니다: %s\n%s",
            name,
            type(error).__name__,
            frames,
        )
        return None


class _Response:
    """응답 하나를 지켜본다. 옮길 것이 있으면 본문을 다 모은 뒤 한 번에 보낸다."""

    def __init__(self, send: Send, language: Language, path: str) -> None:
        self._send = send
        self._language: Language = language
        self._path = path
        # 옮길 응답의 (시작 메시지, 규칙 이름, 규칙)
        self._held: tuple[Message, str, Rules] | None = None
        self._chunks: list[bytes] = []

    async def send(self, message: Message) -> None:
        if message["type"] == "http.response.start":
            await self._on_start(message)
        elif message["type"] == "http.response.body" and self._held is not None:
            self._chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                await self._finish(*self._held)
        else:
            await self._send(message)

    async def _on_start(self, message: Message) -> None:
        headers = MutableHeaders(scope=message)
        if not headers.get("content-type", "").startswith("application/json"):
            await self._send(message)
            return
        headers.add_vary_header("Accept-Language")
        headers["content-language"] = self._language
        found = rules_for(self._path, message["status"]) if self._language == "en" else None
        if found is None:
            await self._send(message)
        else:
            self._held = (message, *found)

    async def _finish(self, start: Message, name: str, rules: Rules) -> None:
        body = b"".join(self._chunks)
        translated = translate_body(body, name, rules) if body else body
        headers = MutableHeaders(scope=start)
        if translated is None:
            headers["content-language"] = "ko"
        else:
            body = translated
            if "content-length" in headers:
                headers["content-length"] = str(len(body))
        await self._send(start)
        await self._send({"type": "http.response.body", "body": body})


class LanguageMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not is_translated_path(scope["path"]):
            await self.app(scope, receive, send)
            return
        response = _Response(send, language_of(scope), scope["path"])
        await self.app(scope, receive, response.send)

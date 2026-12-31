"""공개 서버의 요청 제한: 본문 크기(413)와 함께 도는 계산의 수(429)."""

import asyncio
import json
import math
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from chigis.api.limits import LimitsMiddleware
from chigis.config import Settings
from chigis.zone.analyze import analyze_zone
from tests.store import support
from tests.support import error_envelope, make_app

ZONES = "/api/v1/zones/analyze"
FIT = "/api/v1/georef/fit"
ALTERNATIVES = "/api/v1/alternatives/analyze"
ECHO = "/api/v1/_probe/echo"
EN = {"Accept-Language": "en"}
TOO_LARGE_KO = "보낸 내용이 너무 큽니다. 1KB 이하로 줄여 주세요."
TOO_LARGE_EN = "The request is too large. Keep it under 1 KB."
BUSY_KO = "지금 다른 분석을 처리하고 있습니다. 잠시 뒤 다시 시도해 주세요."
BUSY_EN = "The server is busy with other analyses. Try again in a moment."


def app_with(data_dir: Path, **limits: int) -> FastAPI:
    settings = Settings(
        _env_file=None,
        data_dir=data_dir,
        frontend_dir=data_dir / "no-frontend",
        **limits,  # type: ignore[arg-type]
    )
    return make_app(settings)


def padded(size: int) -> bytes:
    """`_probe/echo`가 받아들이는 `size`바이트의 JSON."""
    frame = len(b'{"name":"","count":1}')
    return b'{"name":"' + b"a" * (size - frame) + b'","count":1}'


# --- 본문 크기 ---------------------------------------------------------------------------------


@pytest.fixture
def small(tmp_path: Path) -> TestClient:
    return TestClient(app_with(tmp_path, max_body_kb=1), raise_server_exceptions=False)


def post(client: TestClient, content: bytes | Iterator[bytes], **headers: str) -> Any:
    headers = {"content-type": "application/json", **headers}
    return client.post(ECHO, content=content, headers=headers)


def test_a_body_at_the_limit_passes_and_one_byte_more_does_not(small: TestClient) -> None:
    at_limit = post(small, padded(1024))
    over = post(small, padded(1025))

    assert at_limit.status_code == 200
    assert len(at_limit.json()["name"]) == 1024 - len(b'{"name":"","count":1}')
    assert over.status_code == 413
    assert over.json() == error_envelope("request_too_large", TOO_LARGE_KO)
    assert over.headers["content-language"] == "ko"
    assert over.headers["connection"] == "close"


def test_the_size_error_is_english_when_asked(small: TestClient) -> None:
    response = post(small, padded(2000), **{"Accept-Language": "en"})

    assert response.json() == error_envelope("request_too_large", TOO_LARGE_EN)
    assert response.headers["content-language"] == "en"
    assert response.headers["vary"] == "Accept-Language"


@pytest.mark.parametrize(("size", "status"), [(1024, 200), (1025, 413)])
def test_a_chunked_body_is_counted(small: TestClient, size: int, status: int) -> None:
    content = padded(size)

    response = post(small, iter([content[:100], content[100:]]))

    assert response.request.headers["transfer-encoding"] == "chunked"
    assert response.status_code == status


class Recorder:
    """ASGI의 `receive`와 `send`를 흉내 낸다."""

    def __init__(self, *messages: Message) -> None:
        self.waiting = list(messages)
        self.sent: list[Message] = []

    async def receive(self) -> Message:
        return self.waiting.pop(0)

    async def send(self, message: Message) -> None:
        self.sent.append(message)

    @property
    def status(self) -> int | None:
        return self.sent[0]["status"] if self.sent else None


def chunk(body: bytes, more: bool = True) -> Message:
    return {"type": "http.request", "body": body, "more_body": more}


def scope_of(path: str = ZONES, method: str = "POST", **headers: str) -> Scope:
    return {
        "type": "http",
        "method": method,
        "path": path,
        "headers": [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()],
    }


class App:
    """받은 본문을 모으고 200으로 답하는 앱."""

    def __init__(self) -> None:
        self.bodies: list[bytes] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.bodies.append((await receive())["body"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})


def limits(app: ASGIApp, calculations: int = 1) -> LimitsMiddleware:
    return LimitsMiddleware(app, max_body_kb=1, max_calculations=calculations)


def run(middleware: LimitsMiddleware, scope: Scope, recorder: Recorder) -> None:
    asyncio.run(middleware(scope, recorder.receive, recorder.send))


def test_a_declared_length_over_the_limit_is_refused_without_reading() -> None:
    app, recorder = App(), Recorder(chunk(b"x"))

    run(limits(app), scope_of(content_length="1025"), recorder)

    assert recorder.status == 413
    assert recorder.waiting == [chunk(b"x")]
    assert app.bodies == []


def test_reading_stops_when_the_bytes_exceed_the_limit() -> None:
    app = App()
    recorder = Recorder(chunk(b"a" * 600), chunk(b"b" * 600), chunk(b"c", more=False))

    run(limits(app), scope_of(), recorder)

    assert recorder.status == 413
    assert recorder.waiting == [chunk(b"c", more=False)]
    assert app.bodies == []


def test_the_app_gets_the_chunks_as_one_body() -> None:
    app = App()
    recorder = Recorder(chunk(b"a" * 512), chunk(b"b" * 512), chunk(b"", more=False))

    run(limits(app), scope_of(), recorder)

    assert recorder.status == 200
    assert app.bodies == [b"a" * 512 + b"b" * 512]


def test_a_disconnect_while_sending_takes_no_slot() -> None:
    app = App()
    middleware = limits(app)
    gone = Recorder(chunk(b"a"), {"type": "http.disconnect"})
    after = Recorder(chunk(b"ok", more=False))

    run(middleware, scope_of(), gone)
    run(middleware, scope_of(), after)

    assert gone.sent == []
    assert app.bodies == [b"ok"]


def test_other_scopes_pass_through() -> None:
    seen = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["type"])

    run(limits(app), {"type": "lifespan"}, Recorder())

    assert seen == ["lifespan"]


def test_a_zone_with_two_thousand_vertices_passes_the_default_limit(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    east, north = support.BASE_E + 500, support.BASE_N + 300
    ring = [
        list(
            support.lonlat(
                east + 200 * math.cos(2 * math.pi * i / 2000),
                north + 200 * math.sin(2 * math.pi * i / 2000),
            )
        )
        for i in range(2000)
    ]
    body = {
        "name": "시험용 검토 구역",
        "geometry": {"type": "Polygon", "coordinates": [[*ring, ring[0]]]},
        "conditions": {"development_type": "road"},
    }
    client = TestClient(app_with(tmp_path))

    response = client.post(ZONES, json=body)

    assert len(json.dumps(body)) > 50_000
    assert response.status_code == 200, response.text


# --- 함께 도는 계산 ----------------------------------------------------------------------------


class Gate:
    """풀어 줄 때까지 답하지 않는 앱."""

    def __init__(self, failure: BaseException | None = None) -> None:
        self.entered = 0
        self.failure = failure
        self.release = asyncio.Event()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.entered += 1
        await self.release.wait()
        if self.failure is not None:
            raise self.failure
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})


async def call(middleware: LimitsMiddleware, scope: Scope) -> Recorder:
    recorder = Recorder(chunk(b"", more=False))
    await middleware(scope, recorder.receive, recorder.send)
    return recorder


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


def test_requests_over_the_limit_are_refused_at_once_and_the_slot_returns() -> None:
    async def scenario() -> None:
        gate = Gate()
        middleware = limits(gate, calculations=2)
        running = [asyncio.create_task(call(middleware, scope_of(path))) for path in (ZONES, FIT)]
        await settle()

        for path in (ZONES, FIT):
            refused = await call(middleware, scope_of(path))
            assert refused.status == 429
            headers = dict(refused.sent[0]["headers"])
            assert headers[b"retry-after"] == b"5"
            assert json.loads(refused.sent[1]["body"]) == error_envelope(
                "too_many_requests", BUSY_KO
            )
        assert gate.entered == 2

        gate.release.set()
        assert [recorder.status for recorder in await asyncio.gather(*running)] == [200, 200]
        assert (await call(middleware, scope_of())).status == 200

    asyncio.run(scenario())


def test_the_alternatives_analysis_takes_the_same_slots() -> None:
    async def scenario() -> None:
        gate = Gate()
        middleware = limits(gate)
        busy = asyncio.create_task(call(middleware, scope_of(ALTERNATIVES)))
        await settle()

        for path in (ALTERNATIVES, ZONES):
            assert (await call(middleware, scope_of(path))).status == 429
        assert gate.entered == 1
        gate.release.set()
        assert (await busy).status == 200

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "scope",
    [scope_of(method="GET"), scope_of("/api/v1/meta"), scope_of("/api/v1/zones/analyze/")],
)
def test_other_requests_are_not_counted(scope: Scope) -> None:
    async def scenario() -> None:
        gate = Gate()
        middleware = limits(gate)
        busy = asyncio.create_task(call(middleware, scope_of()))
        await settle()
        other = asyncio.create_task(call(middleware, scope))
        await settle()

        assert gate.entered == 2
        gate.release.set()
        await asyncio.gather(busy, other)

    asyncio.run(scenario())


@pytest.mark.parametrize("end", [RuntimeError("boom"), "cancel"])
def test_the_slot_returns_after_an_error_or_a_cancellation(end: RuntimeError | str) -> None:
    async def scenario() -> None:
        gate = Gate(end if isinstance(end, RuntimeError) else None)
        middleware = limits(gate)
        first = asyncio.create_task(call(middleware, scope_of()))
        await settle()
        if end == "cancel":
            first.cancel()
        else:
            gate.release.set()
        with pytest.raises((RuntimeError, asyncio.CancelledError)):
            await first

        gate.failure = None
        gate.release.set()
        assert (await call(middleware, scope_of())).status == 200

    asyncio.run(scenario())


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[threading.Event, threading.Event]]:
    """구역 계산을 (시작했음, 풀어 주기) 신호로 붙잡는다."""
    started, release = threading.Event(), threading.Event()
    real: Callable[..., Any] = analyze_zone

    def slow(*args: Any) -> Any:
        started.set()
        assert release.wait(30)
        return real(*args)

    monkeypatch.setattr("chigis.api.zones.analyze_zone", slow)
    yield started, release
    release.set()


def test_the_server_answers_429_in_both_languages_while_analysing(
    tmp_path: Path, held: tuple[threading.Event, threading.Event]
) -> None:
    started, release = held
    support.build_world(tmp_path)
    app = app_with(tmp_path, max_calculations=1)
    west, south = support.lonlat(support.BASE_E + 110, support.BASE_N + 110)
    east, north = support.lonlat(support.BASE_E + 390, support.BASE_N + 390)
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    body = {
        "name": "시험용 검토 구역",
        "geometry": {"type": "Polygon", "coordinates": [ring]},
        "conditions": {"development_type": "road"},
    }
    first: list[int] = []
    worker = threading.Thread(
        target=lambda: first.append(TestClient(app).post(ZONES, json=body).status_code)
    )
    worker.start()
    assert started.wait(30)

    client = TestClient(app)
    korean = client.post(ZONES, json=body)
    english = client.post(ZONES, json=body, headers=EN)
    health = client.get("/api/v1/health")
    release.set()
    worker.join(30)

    assert first == [200]
    assert korean.status_code == english.status_code == 429
    assert korean.json() == error_envelope("too_many_requests", BUSY_KO)
    assert english.json() == error_envelope("too_many_requests", BUSY_EN)
    assert english.headers["retry-after"] == "5"
    assert english.headers["content-language"] == "en"
    assert health.status_code == 200
    assert client.post(ZONES, json=body).status_code == 200


# --- 설정 ---------------------------------------------------------------------------------------


def test_the_limits_have_defaults() -> None:
    settings = Settings(_env_file=None)

    assert (settings.max_body_kb, settings.max_calculations, settings.preload) == (512, 2, False)


@pytest.mark.parametrize("name", ["CHIGIS_MAX_BODY_KB", "CHIGIS_MAX_CALCULATIONS"])
@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_a_limit_below_one_is_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValueError, match=name.removeprefix("CHIGIS_").lower()):
        Settings(_env_file=None)

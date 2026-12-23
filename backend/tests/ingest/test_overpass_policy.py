"""Overpass 서버 정책(재시도 간격, 즉시 중단, 읽기 시간 제한). 실제 서버에는 접속하지 않는다."""

from pathlib import Path

import httpx
import pytest

from chigis.ingest.errors import FetchError, SourceRefusedError
from chigis.ingest.http import HOST_POLICIES, PoliteClient
from tests.data_support import FIXED_NOW, FakeClock

OVERPASS_URL = "https://overpass-api.de/api/interpreter?data=%5Bout%3Ajson%5D"
OTHER_URL = "https://www.khs.go.kr/cha/SearchKindOpenapiList.do?pageIndex=1"

Step = httpx.Response | Exception


class Script:
    """요청마다 정해 둔 응답이나 예외를 차례로 내보낸다. 읽기 시간 제한도 기록한다."""

    def __init__(self, clock: FakeClock, steps: list[Step] | None = None) -> None:
        self.clock = clock
        self.steps = list(steps or [])
        self.timeouts: list[dict[str, float | None]] = []
        self.urls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.clock.now += 0.2
        self.timeouts.append(dict(request.extensions["timeout"]))
        self.urls.append(str(request.url))
        step = self.steps.pop(0) if self.steps else httpx.Response(200, content=b"{}")
        if isinstance(step, Exception):
            raise step
        return step


def make(clock: FakeClock, script: Script) -> PoliteClient:
    return PoliteClient(
        transport=httpx.MockTransport(script),
        clock=clock.monotonic,
        sleep=clock.sleep,
        now=lambda: FIXED_NOW,
    )


def get(client: PoliteClient, url: str, folder: Path) -> None:
    with client.download(url, folder / "out.json", max_bytes=1000) as pending:
        pending.commit()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def test_overpass_has_its_own_policy_with_the_agreed_values() -> None:
    policy = HOST_POLICIES["overpass-api.de"]

    assert policy.label == "Overpass API"
    assert policy.retry_delays == (40.0, 80.0, 120.0)
    assert policy.min_interval == 10.0
    assert policy.refuse_statuses == frozenset({403, 429})
    assert policy.read_timeout == 190.0


def test_502_is_retried_after_40_80_and_120_seconds_then_the_run_fails(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock, [httpx.Response(502)] * 4)
    client = make(clock, script)

    with pytest.raises(FetchError) as caught:
        get(client, OVERPASS_URL, tmp_path)

    assert clock.sleeps == [40.0, 80.0, 120.0]
    assert len(script.urls) == 4
    assert "Overpass API 서버가 계속 응답하지 않습니다(HTTP 502)" in str(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_a_502_followed_by_success_keeps_the_download(clock: FakeClock, tmp_path: Path) -> None:
    script = Script(clock, [httpx.Response(502), httpx.Response(200, content=b'{"a":1}')])
    client = make(clock, script)

    get(client, OVERPASS_URL, tmp_path)

    assert clock.sleeps == [40.0]
    assert (tmp_path / "out.json").read_bytes() == b'{"a":1}'
    assert client.request_count == 2


def test_504_and_timeouts_follow_the_same_schedule(clock: FakeClock, tmp_path: Path) -> None:
    script = Script(
        clock,
        [
            httpx.Response(504),
            httpx.ReadTimeout("시험용 시간 초과"),
            httpx.Response(200, content=b"{}"),
        ],
    )
    client = make(clock, script)

    get(client, OVERPASS_URL, tmp_path)

    assert clock.sleeps == [40.0, 80.0]


@pytest.mark.parametrize("status", [403, 429])
def test_403_and_429_stop_at_once_and_the_server_is_not_asked_again(
    clock: FakeClock, tmp_path: Path, status: int
) -> None:
    script = Script(clock, [httpx.Response(status)])
    client = make(clock, script)

    with pytest.raises(SourceRefusedError) as first:
        get(client, OVERPASS_URL, tmp_path)
    with pytest.raises(SourceRefusedError):
        get(client, OVERPASS_URL, tmp_path)

    assert first.value.label == "Overpass API"
    assert first.value.reason == f"HTTP {status}"
    assert len(script.urls) == 1
    assert clock.sleeps == []
    assert list(tmp_path.iterdir()) == []


def test_two_queries_are_ten_seconds_apart_and_never_overlap(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock)
    client = make(clock, script)

    get(client, OVERPASS_URL, tmp_path)
    get(client, OVERPASS_URL + "2", tmp_path)

    assert clock.sleeps == [10.0]


def test_overpass_waits_longer_for_the_response_than_other_servers(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock)
    client = make(clock, script)

    get(client, OVERPASS_URL, tmp_path)
    get(client, OTHER_URL, tmp_path)

    overpass, other = script.timeouts
    assert overpass["read"] == 190.0
    assert overpass["connect"] == 15.0
    assert other["read"] == 60.0
    assert other["connect"] == 15.0


def test_the_query_goes_out_percent_encoded_in_a_get_request(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock)
    client = make(clock, script)

    get(client, OVERPASS_URL, tmp_path)

    assert script.urls == [OVERPASS_URL]

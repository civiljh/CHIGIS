import errno
import itertools
import socket
import ssl
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest

from chigis.ingest.errors import FetchError, InvalidDownloadError, SourceRefusedError
from chigis.ingest.http import PoliteClient
from tests.data_support import FIXED_NOW, FakeClock

KHS_URL = "https://www.khs.go.kr/cha/SearchKindOpenapiList.do?pageIndex=1"
GIS_URL = "https://gis-heritage.go.kr/board/heritageDownload/downloadFilesAll2.do?x=1"
OTHER_URL = "https://example.invalid/data.bin"

Step = httpx.Response | Exception


class Script:
    """요청마다 정해 둔 응답이나 예외를 차례로 내보내고, 요청 시각을 가짜 시계로 기록한다."""

    def __init__(self, clock: FakeClock, steps: list[Step] | None = None, latency: float = 0.2):
        self.clock = clock
        self.steps = list(steps or [])
        self.latency = latency
        self.starts: list[float] = []
        self.ends: list[float] = []
        self.hosts: list[str] = []
        self.agents: list[str | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.starts.append(self.clock.now)
        self.clock.now += self.latency
        self.ends.append(self.clock.now)
        self.hosts.append(request.url.host)
        self.agents.append(request.headers.get("user-agent"))
        step = self.steps.pop(0) if self.steps else httpx.Response(200, content=b"ok")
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


def fetch(client: PoliteClient, url: str, folder: Path, *, name: str = "out.bin") -> bytes:
    with client.download(url, folder / name, max_bytes=1000) as pending:
        pending.commit()
    return (folder / name).read_bytes()


def leftovers(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.rglob("*") if path.name.endswith(".part"))


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def test_every_request_carries_the_generic_user_agent(clock: FakeClock, tmp_path: Path) -> None:
    script = Script(clock)
    client = make(clock, script)

    fetch(client, KHS_URL, tmp_path)

    assert script.agents == ["geo-data-fetcher/0.1"]


def test_download_is_written_to_a_part_file_until_committed(
    clock: FakeClock, tmp_path: Path
) -> None:
    client = make(clock, Script(clock, [httpx.Response(200, content=b"abc")]))
    final = tmp_path / "sub" / "out.bin"

    with client.download(KHS_URL, final, max_bytes=100) as pending:
        assert pending.part.name == "out.bin.part"
        assert pending.part.read_bytes() == b"abc"
        assert not final.exists()
        assert (pending.result.size_bytes, pending.result.retrieved_at) == (3, FIXED_NOW)
        assert pending.result.sha256 == (
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        )
        pending.commit()

    assert final.read_bytes() == b"abc"
    assert leftovers(tmp_path) == []


def test_download_that_is_not_committed_is_discarded(clock: FakeClock, tmp_path: Path) -> None:
    client = make(clock, Script(clock))

    with client.download(KHS_URL, tmp_path / "out.bin", max_bytes=100):
        pass

    assert list(tmp_path.iterdir()) == []


def test_download_is_discarded_when_the_caller_fails_while_validating(
    clock: FakeClock, tmp_path: Path
) -> None:
    client = make(clock, Script(clock))

    with pytest.raises(RuntimeError), client.download(KHS_URL, tmp_path / "o.bin", max_bytes=9):
        raise RuntimeError("검증 실패")

    assert list(tmp_path.iterdir()) == []


def test_national_heritage_servers_get_one_and_a_half_seconds_after_each_response(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock, latency=0.3)
    client = make(clock, script)

    for number in range(4):
        fetch(client, KHS_URL, tmp_path, name=f"k{number}")
    for number in range(3):
        fetch(client, GIS_URL, tmp_path, name=f"g{number}")

    def gaps(host: str) -> list[float]:
        picks = [i for i, name in enumerate(script.hosts) if name == host]
        return [script.starts[b] - script.ends[a] for a, b in itertools.pairwise(picks)]

    for host in ("www.khs.go.kr", "gis-heritage.go.kr"):
        assert len(gaps(host)) >= 2
        assert all(1.5 - 1e-9 <= gap <= 1.5 + 1e-6 for gap in gaps(host))


def test_both_national_heritage_hosts_share_one_turn_and_one_refusal_memory(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock, latency=0.3)
    client = make(clock, script)

    fetch(client, GIS_URL, tmp_path, name="a")
    fetch(client, KHS_URL, tmp_path, name="b")
    fetch(client, GIS_URL, tmp_path, name="c")

    assert script.hosts == ["gis-heritage.go.kr", "www.khs.go.kr", "gis-heritage.go.kr"]
    for before, after in itertools.pairwise(range(3)):
        assert script.starts[after] - script.ends[before] == pytest.approx(1.5)


def test_a_refusal_from_one_national_heritage_host_stops_requests_to_the_other(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock, [httpx.Response(429)])
    client = make(clock, script)
    with pytest.raises(SourceRefusedError):
        fetch(client, GIS_URL, tmp_path, name="a")

    with pytest.raises(SourceRefusedError):
        fetch(client, KHS_URL, tmp_path, name="b")

    assert script.hosts == ["gis-heritage.go.kr"]


def test_first_request_does_not_wait(clock: FakeClock, tmp_path: Path) -> None:
    client = make(clock, Script(clock))

    fetch(client, KHS_URL, tmp_path)

    assert clock.sleeps == []


def test_unknown_hosts_use_the_default_one_second_interval(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock, latency=0.0)
    client = make(clock, script)

    fetch(client, OTHER_URL, tmp_path, name="a")
    fetch(client, OTHER_URL, tmp_path, name="b")

    assert script.starts[1] - script.ends[0] == pytest.approx(1.0)


def test_requests_to_one_host_never_overlap_even_from_several_threads(
    clock: FakeClock, tmp_path: Path
) -> None:
    guard = threading.Lock()
    state = {"active": 0, "peak": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        with guard:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
        time.sleep(0.02)
        with guard:
            state["active"] -= 1
        return httpx.Response(200, content=b"x")

    client = PoliteClient(
        transport=httpx.MockTransport(handler), clock=clock.monotonic, sleep=clock.sleep
    )
    threads = [
        threading.Thread(target=fetch, args=(client, KHS_URL, tmp_path), kwargs={"name": f"t{n}"})
        for n in range(5)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert state["peak"] == 1
    assert client.request_count == 5


REFUSALS: list[Callable[[], Step]] = [
    lambda: httpx.Response(429),
    lambda: httpx.Response(403),
    lambda: httpx.ConnectError("시험용 연결 거부"),
    lambda: httpx.ReadError("시험용 연결 끊김"),
    lambda: httpx.RemoteProtocolError("시험용 서버 연결 종료"),
]


@pytest.mark.parametrize("refusal", REFUSALS, ids=["429", "403", "connect", "read", "protocol"])
def test_refusal_stops_at_once_without_retry(
    clock: FakeClock, tmp_path: Path, refusal: Callable[[], Step]
) -> None:
    script = Script(clock, [refusal()])
    client = make(clock, script)

    with pytest.raises(SourceRefusedError) as caught:
        fetch(client, KHS_URL, tmp_path)

    assert client.request_count == 1
    assert clock.sleeps == []
    assert caught.value.host == "www.khs.go.kr"
    assert caught.value.label == "국가유산청"
    assert "국가유산청" in str(caught.value)
    assert leftovers(tmp_path) == []


def test_after_a_refusal_the_same_server_is_not_contacted_again(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock, [httpx.Response(429)])
    client = make(clock, script)
    with pytest.raises(SourceRefusedError):
        fetch(client, KHS_URL, tmp_path, name="a")

    with pytest.raises(SourceRefusedError):
        fetch(client, KHS_URL, tmp_path, name="b")

    assert client.request_count == 1
    assert len(script.starts) == 1
    assert fetch(client, OTHER_URL, tmp_path, name="c") == b"ok"


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_server_errors_are_retried_twice_with_growing_delay(
    clock: FakeClock, tmp_path: Path, status: int
) -> None:
    script = Script(clock, [httpx.Response(status)] * 3)
    client = make(clock, script)

    with pytest.raises(FetchError, match="계속 응답하지 않습니다"):
        fetch(client, KHS_URL, tmp_path)

    assert client.request_count == 3
    assert clock.sleeps == [10.0, 30.0]
    assert leftovers(tmp_path) == []


def test_a_retry_can_succeed(clock: FakeClock, tmp_path: Path) -> None:
    script = Script(clock, [httpx.Response(503), httpx.Response(200, content=b"fine")])
    client = make(clock, script)

    assert fetch(client, KHS_URL, tmp_path) == b"fine"
    assert client.request_count == 2
    assert clock.sleeps == [10.0]


def test_timeouts_are_retried_like_server_errors(clock: FakeClock, tmp_path: Path) -> None:
    script = Script(clock, [httpx.ReadTimeout("시험용 시간 초과")] * 3)
    client = make(clock, script)

    with pytest.raises(FetchError, match="시간 초과"):
        fetch(client, KHS_URL, tmp_path)

    assert client.request_count == 3
    assert clock.sleeps == [10.0, 30.0]


@pytest.mark.parametrize("status", [301, 302, 400, 404, 410])
def test_other_statuses_fail_without_retry_or_redirect(
    clock: FakeClock, tmp_path: Path, status: int
) -> None:
    script = Script(clock, [httpx.Response(status, headers={"Location": "https://x.invalid/"})])
    client = make(clock, script)

    with pytest.raises(FetchError, match=f"HTTP {status}"):
        fetch(client, KHS_URL, tmp_path)

    assert client.request_count == 1


def _chained(outer: Exception, cause: BaseException) -> Callable[[], Step]:
    def build() -> Step:
        outer.__cause__ = cause
        return outer

    return build


@pytest.mark.parametrize(
    ("cause", "message"),
    [
        (socket.gaierror(-2, "Name or service not known"), "주소를 찾지 못했습니다"),
        (ssl.SSLError("시험용 인증서 오류"), "TLS"),
        (OSError(errno.ENETUNREACH, "Network is unreachable"), "네트워크에 연결할 수 없습니다"),
    ],
    ids=["dns", "tls", "network-down"],
)
def test_local_or_certificate_problems_are_not_treated_as_server_refusal(
    clock: FakeClock, tmp_path: Path, cause: BaseException, message: str
) -> None:
    script = Script(clock, [_chained(httpx.ConnectError("시험용"), cause)()])
    client = make(clock, script)

    with pytest.raises(FetchError, match=message) as caught:
        fetch(client, KHS_URL, tmp_path)

    assert not isinstance(caught.value, SourceRefusedError)
    assert client.request_count == 1


def test_declared_size_over_the_limit_is_rejected_without_saving(
    clock: FakeClock, tmp_path: Path
) -> None:
    client = make(clock, Script(clock, [httpx.Response(200, content=b"x" * 50)]))

    with (
        pytest.raises(InvalidDownloadError, match="허용 크기"),
        client.download(KHS_URL, tmp_path / "o.bin", max_bytes=10),
    ):
        pass

    assert list(tmp_path.iterdir()) == []


def test_streamed_size_over_the_limit_is_rejected_without_saving(
    clock: FakeClock, tmp_path: Path
) -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(10):
            yield b"x" * 10

    client = make(clock, Script(clock, [httpx.Response(200, content=chunks())]))

    with (
        pytest.raises(InvalidDownloadError, match="허용 크기"),
        client.download(KHS_URL, tmp_path / "o.bin", max_bytes=25),
    ):
        pass

    assert list(tmp_path.iterdir()) == []


def test_url_without_host_is_rejected(clock: FakeClock, tmp_path: Path) -> None:
    client = make(clock, Script(clock))

    with pytest.raises(FetchError, match="호스트"):
        client.download("not-a-url", tmp_path / "o.bin", max_bytes=10)

    assert client.request_count == 0


# --- 허용한 호스트로의 옮김 ----------------------------------------------------------------------

PAPER_URL = "https://www.mdpi.com/2071-1050/11/6/1565/pdf"
PAPER_HOSTS = ("mdpi.com", "mdpi-res.com", "springer.com")


def moved(location: str, status: int = 302) -> httpx.Response:
    return httpx.Response(status, headers={"Location": location})


def fetch_paper(client: PoliteClient, folder: Path, url: str = PAPER_URL) -> tuple[bytes, str]:
    with client.download(
        url, folder / "p.pdf", max_bytes=1000, redirect_hosts=PAPER_HOSTS
    ) as pending:
        pending.commit()
    return (folder / "p.pdf").read_bytes(), pending.result.url


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_move_to_an_allowed_host_is_followed_as_its_own_request(
    clock: FakeClock, tmp_path: Path, status: int
) -> None:
    target = "https://mdpi-res.com/d/x.pdf?download=1"
    script = Script(clock, [moved(target, status), httpx.Response(200, content=b"z")])
    client = make(clock, script)

    content, url = fetch_paper(client, tmp_path)

    assert (content, url) == (b"z", PAPER_URL)
    assert script.hosts == ["www.mdpi.com", "mdpi-res.com"]
    assert client.request_count == 2
    # MDPI의 두 호스트는 한 서버로 보고 5초를 둔다.
    assert clock.sleeps == [5.0]


def test_a_move_on_the_same_server_and_a_relative_address_are_followed(
    clock: FakeClock, tmp_path: Path
) -> None:
    url = "https://link.springer.com/content/pdf/10.0000/test.pdf"
    script = Script(clock, [moved("/content/pdf/10.0000/test.pdf?error=cookies_not_supported")])
    client = make(clock, script)

    content, first = fetch_paper(client, tmp_path, url)

    assert (content, first) == (b"ok", url)
    assert script.hosts == ["link.springer.com", "link.springer.com"]
    assert clock.sleeps == [5.0]


@pytest.mark.parametrize(
    "location",
    [
        "https://example.invalid/x.pdf",
        "https://mdpi-res.com.example.invalid/x.pdf",
        "http://mdpi-res.com/x.pdf",
        "https://user@mdpi-res.com/x.pdf",
        "https://mdpi-res.com:8443/x.pdf",
        "//example.invalid/x.pdf",
    ],
)
def test_a_move_anywhere_else_is_refused(clock: FakeClock, tmp_path: Path, location: str) -> None:
    script = Script(clock, [moved(location)])
    client = make(clock, script)

    with pytest.raises(FetchError, match="옮기려 해"):
        fetch_paper(client, tmp_path)

    assert client.request_count == 1
    assert leftovers(tmp_path) == []
    assert not (tmp_path / "p.pdf").exists()


def test_more_than_three_moves_stop(clock: FakeClock, tmp_path: Path) -> None:
    script = Script(clock, [moved(f"https://mdpi-res.com/{n}") for n in range(4)])
    client = make(clock, script)

    with pytest.raises(FetchError, match="3번 넘게"):
        fetch_paper(client, tmp_path)

    assert client.request_count == 4
    assert leftovers(tmp_path) == []


def test_a_refusal_after_a_move_stops_that_server_for_the_run(
    clock: FakeClock, tmp_path: Path
) -> None:
    script = Script(clock, [moved("https://mdpi-res.com/x.pdf"), httpx.Response(403)])
    client = make(clock, script)

    with pytest.raises(SourceRefusedError) as caught:
        fetch_paper(client, tmp_path)
    with pytest.raises(SourceRefusedError):
        fetch_paper(client, tmp_path)

    assert caught.value.label == "MDPI"
    assert client.request_count == 2


def test_a_move_without_an_address_fails(clock: FakeClock, tmp_path: Path) -> None:
    client = make(clock, Script(clock, [httpx.Response(302)]))

    with pytest.raises(FetchError, match="HTTP 302"):
        fetch_paper(client, tmp_path)

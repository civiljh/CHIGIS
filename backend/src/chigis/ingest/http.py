"""공공 서버에 부담을 주지 않는 요청기.

- 호스트마다 동시 요청은 1개이고, 이전 요청이 끝난 뒤 정해진 간격이 지나야 다음 요청을 보낸다.
- 연결 거부·끊김, 403, 429는 서버가 거부한 것으로 보고 **재시도하지 않고** 즉시 멈춘다.
  같은 실행 안에서는 거부당한 서버에 다시 요청하지 않는다.
- 5xx와 시간 초과만 간격을 늘려 최대 두 번 다시 시도한다.
- 응답은 `.part` 임시 파일에 쓰고, 호출한 쪽이 검증한 뒤에만 최종 이름으로 바꾼다.
- 주소 옮김(redirect)은 따라가지 않는다. 호출한 쪽이 허용할 호스트를 줄 때만 그 호스트의 https
  주소로 따라간다.
"""

import errno
import hashlib
import socket
import ssl
import threading
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Final, Self
from urllib.parse import urljoin, urlsplit

import httpx

from chigis.ingest.errors import FetchError, InvalidDownloadError, SourceRefusedError
from chigis.ingest.files import part_path

# 사용자·프로젝트 이름을 넣지 않는다.
USER_AGENT: Final = "geo-data-fetcher/0.1"
CONNECT_TIMEOUT: Final = 15.0
DEFAULT_READ_TIMEOUT: Final = 60.0
REDIRECT_STATUSES: Final = frozenset({301, 302, 303, 307, 308})
MAX_REDIRECTS: Final = 3


@dataclass(frozen=True)
class HostPolicy:
    label: str | None
    """사용자에게 보이는 기관 이름. 없으면 호스트 이름을 쓴다."""
    min_interval: float
    """이전 요청이 끝난 뒤 다음 요청을 보내기까지 기다릴 최소 초."""
    refuse_statuses: frozenset[int] = frozenset({403, 429})
    retry_delays: tuple[float, ...] = (10.0, 30.0)
    """5xx·시간 초과 때 다시 시도하기 전에 기다릴 초. 길이가 곧 최대 재시도 횟수다."""
    group: str | None = None
    """같은 이름의 정책을 쓰는 호스트들은 하나의 서버처럼 취급한다. 동시 요청 1개, 요청 간격,
    거부 기억을 호스트별이 아니라 이 묶음 전체에 적용한다. 없으면 호스트(등록한 접미사)별이다."""
    read_timeout: float | None = None
    """응답을 기다리는 최대 초. 없으면 요청기의 기본값(60초)을 쓴다. 서버가 계산을 끝낸 뒤에야
    응답을 보내기 시작하는 질의 서버는 서버 쪽 제한 시간보다 길게 잡는다."""


# 2026-12-18에 이 서버는 빠른 요청 약 200건 뒤 연결을 거부했다(ADR-0003).
# 두 호스트가 같은 기관이므로 한 묶음으로 취급한다(요청 간격과 거부 기억을 함께 쓴다).
_KHS: Final = HostPolicy(label="국가유산청", min_interval=1.5, group="khs")
# 자원봉사로 운영되는 서버다. 2026-12-18에 5번 중 3번 502·504를 바로 돌려줬으므로 40·80·120초
# 간격으로 최대 세 번 다시 시도한다. 질의는 서버 쪽 제한 시간이 최대 150초라 그보다 길게 기다린다.
# 두 질의(경계, 하천) 사이에는 10초를 둔다. 403·429는 기본 정책대로 즉시 멈춘다.
_OVERPASS: Final = HostPolicy(
    label="Overpass API",
    min_interval=10.0,
    retry_delays=(40.0, 80.0, 120.0),
    read_timeout=190.0,
)
# 논문 출판사에서 공개 PDF를 몇 편 받을 뿐이지만 5초 간격을 둔다. MDPI의 두 호스트는 한 서버로 본다.
_MDPI: Final = HostPolicy(label="MDPI", min_interval=5.0, group="mdpi")
HOST_POLICIES: Final[Mapping[str, HostPolicy]] = {
    "khs.go.kr": _KHS,
    "gis-heritage.go.kr": _KHS,
    "overpass-api.de": _OVERPASS,
    "mdpi.com": _MDPI,
    "mdpi-res.com": _MDPI,
    "copernicus.org": HostPolicy(label="Copernicus Publications", min_interval=5.0),
    "springer.com": HostPolicy(label="Springer Nature", min_interval=5.0),
    "silkroadsarchaeoheritage.org": HostPolicy(
        label="Silk Roads Archaeology and Heritage", min_interval=5.0
    ),
    "plos.org": HostPolicy(label="PLOS", min_interval=5.0),
}
# 정책이 정해지지 않은 서버. 데이터셋을 추가할 때 위 표에 서버별 정책을 등록한다.
DEFAULT_POLICY: Final = HostPolicy(label=None, min_interval=1.0)

_LOCAL_NETWORK_ERRNOS: Final = frozenset({errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN})


@dataclass(frozen=True)
class DownloadResult:
    url: str
    status: int
    size_bytes: int
    sha256: str
    retrieved_at: datetime


class PendingDownload:
    """끝까지 받았지만 아직 최종 이름이 아닌 파일. `with`를 벗어날 때 확정하지 않았으면 지운다."""

    def __init__(self, part: Path, final: Path, result: DownloadResult) -> None:
        self.part = part
        self.final = final
        self.result = result
        self._committed = False

    def commit(self) -> Path:
        self.part.replace(self.final)
        self._committed = True
        return self.final

    def discard(self) -> None:
        self.part.unlink(missing_ok=True)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if not self._committed:
            self.discard()


class _Retry(Exception):  # noqa: N818 - 내부 신호용
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _Moved(Exception):  # noqa: N818 - 내부 신호용
    def __init__(self, location: str, label: str) -> None:
        super().__init__(location)
        self.location = location
        self.label = label


def _moved_to(url: str, moved: _Moved, allowed: Collection[str]) -> str:
    """옮겨 갈 주소를 확인한다. 허용한 호스트(와 하위 호스트)의 https 주소만 받는다."""
    try:
        target = urljoin(url, moved.location)
        parts = urlsplit(target)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError as exc:
        raise FetchError(f"{moved.label} 서버가 잘못된 주소로 옮기려 해 멈췄습니다.") from exc
    permitted = any(host == name or host.endswith(f".{name}") for name in allowed)
    plain = parts.username is None and parts.password is None and port in (None, 443)
    if parts.scheme != "https" or not plain or not permitted:
        raise FetchError(
            f"{moved.label} 서버가 허용하지 않은 주소({host or '?'})로 옮기려 해 멈췄습니다."
        )
    return target


def _causes(exc: BaseException) -> list[BaseException]:
    chain: list[BaseException] = []
    current: BaseException | None = exc
    while current is not None and current not in chain and len(chain) < 10:
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


def _label(host: str, policy: HostPolicy) -> str:
    return policy.label or host


class PoliteClient:
    """호스트별 속도 제한과 거부 처리를 갖춘 동기 HTTP 요청기."""

    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] | None = None,
        policies: Mapping[str, HostPolicy] | None = None,
        default_policy: HostPolicy = DEFAULT_POLICY,
        timeout: httpx.Timeout | None = None,
    ) -> None:
        self._http = httpx.Client(
            transport=transport,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout or httpx.Timeout(DEFAULT_READ_TIMEOUT, connect=CONNECT_TIMEOUT),
            follow_redirects=False,
        )
        self._clock = clock
        self._sleep = sleep
        self._now = now or (lambda: datetime.now(UTC).replace(microsecond=0))
        self._policies = policies if policies is not None else HOST_POLICIES
        self._default = default_policy
        self._last_done: dict[str, float] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._refused: dict[str, SourceRefusedError] = {}
        self.request_count = 0
        """보낸 요청 수(재시도 포함)."""

    def close(self) -> None:
        self._http.close()

    def now(self) -> datetime:
        """받은 시각을 적을 때 쓰는 시계. 이 요청기를 거치지 않고 읽는 자료(GDAL)도 같이 쓴다."""
        return self._now()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def download(
        self,
        url: str,
        final: Path,
        *,
        max_bytes: int,
        redirect_hosts: Collection[str] | None = None,
    ) -> PendingDownload:
        """`url`을 `final`의 `.part` 임시 파일로 받는다. 호출한 쪽이 검증하고 `commit()`한다.

        `redirect_hosts`를 주면 서버가 옮긴 주소를 그 호스트의 https 주소에 한해 최대 3번 따라간다.
        옮겨 간 요청도 그 호스트의 정책(간격, 거부)을 지키고 요청 수에 센다. 주지 않으면 옮김은
        실패다. 결과의 `url`은 처음 주소다.
        """
        part = part_path(final)
        current = url
        moves = 0
        while True:
            try:
                result = self._fetch_one(
                    current, part, max_bytes, follow=redirect_hosts is not None
                )
            except _Moved as moved:
                if moves == MAX_REDIRECTS:
                    raise FetchError(
                        f"{moved.label} 서버가 주소를 {MAX_REDIRECTS}번 넘게 옮겨 멈췄습니다."
                    ) from moved
                current = _moved_to(current, moved, redirect_hosts or ())
                moves += 1
                continue
            return PendingDownload(part, final, replace(result, url=url))

    def _fetch_one(self, url: str, part: Path, max_bytes: int, *, follow: bool) -> DownloadResult:
        """한 주소를 정책에 따라 받는다(재시도 포함). 옮김은 `follow`일 때 `_Moved`로 알린다."""
        host = (urlsplit(url).hostname or "").lower()
        if not host:
            raise FetchError("요청 주소에 호스트가 없습니다.")
        key, policy = self._policy_for(host)
        refused = self._refused.get(key)
        if refused is not None:
            # 거부당한 서버에는 같은 실행 안에서 다시 요청하지 않는다.
            raise SourceRefusedError(refused.host, refused.reason, label=refused.label)
        part.parent.mkdir(parents=True, exist_ok=True)
        with self._lock_for(key):
            retries = 0
            while True:
                self._wait_for_turn(key, policy)
                try:
                    try:
                        return self._attempt(url, host, policy, part, max_bytes, follow=follow)
                    finally:
                        self._last_done[key] = self._clock()
                except _Retry as retry:
                    if retries >= len(policy.retry_delays):
                        raise FetchError(
                            f"{_label(host, policy)} 서버가 계속 응답하지 않습니다"
                            f"({retry.reason}). 잠시 뒤 다시 실행하세요."
                        ) from retry
                    self._sleep(policy.retry_delays[retries])
                    retries += 1
                    continue
                except SourceRefusedError as refusal:
                    self._refused[key] = refusal
                    raise

    def _policy_for(self, host: str) -> tuple[str, HostPolicy]:
        for suffix, policy in self._policies.items():
            if host == suffix or host.endswith(f".{suffix}"):
                return policy.group or suffix, policy
        return self._default.group or host, self._default

    def _lock_for(self, key: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(key, threading.Lock())

    def _timeout_for(self, policy: HostPolicy) -> httpx.Timeout:
        if policy.read_timeout is None:
            return self._http.timeout
        return httpx.Timeout(policy.read_timeout, connect=CONNECT_TIMEOUT)

    def _wait_for_turn(self, key: str, policy: HostPolicy) -> None:
        last = self._last_done.get(key)
        if last is None:
            return
        remaining = last + policy.min_interval - self._clock()
        if remaining > 0:
            self._sleep(remaining)

    def _attempt(
        self,
        url: str,
        host: str,
        policy: HostPolicy,
        part: Path,
        max_bytes: int,
        *,
        follow: bool,
    ) -> DownloadResult:
        label = _label(host, policy)
        digest = hashlib.sha256()
        size = 0
        self.request_count += 1
        try:
            with self._http.stream("GET", url, timeout=self._timeout_for(policy)) as response:
                status = response.status_code
                if status in policy.refuse_statuses:
                    raise SourceRefusedError(host, f"HTTP {status}", label=policy.label)
                if status >= 500:
                    raise _Retry(f"HTTP {status}")
                location = response.headers.get("location")
                if follow and status in REDIRECT_STATUSES and location:
                    raise _Moved(location, label)
                if status != 200:
                    raise FetchError(
                        f"{label} 서버가 예상하지 못한 응답을 보냈습니다(HTTP {status})."
                    )
                declared = response.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > max_bytes:
                    raise InvalidDownloadError("응답이 허용 크기를 넘어 거부했습니다.")
                with part.open("wb") as sink:
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise InvalidDownloadError("응답이 허용 크기를 넘어 거부했습니다.")
                        digest.update(chunk)
                        sink.write(chunk)
        except httpx.TimeoutException as exc:
            part.unlink(missing_ok=True)
            raise _Retry("시간 초과") from exc
        except httpx.TransportError as exc:
            part.unlink(missing_ok=True)
            raise self._transport_failure(host, policy, exc) from exc
        except httpx.HTTPError as exc:
            part.unlink(missing_ok=True)
            raise FetchError(f"{label} 요청을 처리하지 못했습니다({type(exc).__name__}).") from exc
        except httpx.InvalidURL as exc:
            raise FetchError("요청 주소가 올바르지 않습니다.") from exc
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        return DownloadResult(
            url=url,
            status=200,
            size_bytes=size,
            sha256=digest.hexdigest(),
            retrieved_at=self._now(),
        )

    @staticmethod
    def _transport_failure(
        host: str, policy: HostPolicy, exc: httpx.TransportError
    ) -> FetchError | SourceRefusedError:
        label = _label(host, policy)
        chain = _causes(exc)
        if any(isinstance(cause, ssl.SSLError) for cause in chain):
            return FetchError(f"{label} 서버와 안전한 연결(TLS)을 만들지 못했습니다.")
        if any(isinstance(cause, socket.gaierror) for cause in chain):
            return FetchError(f"{label} 서버 주소를 찾지 못했습니다. 인터넷 연결을 확인하세요.")
        if any(
            isinstance(cause, OSError) and cause.errno in _LOCAL_NETWORK_ERRNOS for cause in chain
        ):
            return FetchError("네트워크에 연결할 수 없습니다. 인터넷 연결을 확인하세요.")
        if isinstance(exc, httpx.ConnectError):
            return SourceRefusedError(host, "연결 거부", label=policy.label)
        if isinstance(exc, httpx.ReadError | httpx.WriteError | httpx.RemoteProtocolError):
            return SourceRefusedError(host, "연결이 끊김", label=policy.label)
        return FetchError(f"{label} 요청에 실패했습니다({type(exc).__name__}).")

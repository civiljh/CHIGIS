"""지금 명령이나 서버가 맡은 도시. 환경변수 `CHIGIS_REGION`(기본 gyeongju)을 처음 한 번 읽는다.

값은 쓰는 때마다 `current()`로 읽는다. 모듈을 가져올 때 상수로 굳히지 않는다.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

from chigis.region.loader import load_region
from chigis.region.profile import RegionProfile

REGION_ENV: Final = "CHIGIS_REGION"
DEFAULT_REGION: Final = "gyeongju"

_loaded: RegionProfile | None = None
_overrides: list[RegionProfile] = []


def current() -> RegionProfile:
    """지금 도시의 프로필."""
    global _loaded
    if _overrides:
        return _overrides[-1]
    if _loaded is None:
        # `Settings`처럼 빈 값은 기본값으로 본다. `.env`는 읽지 않는다.
        _loaded = load_region(os.environ.get(REGION_ENV, "").strip() or DEFAULT_REGION)
    return _loaded


@contextmanager
def use(profile: RegionProfile) -> Iterator[RegionProfile]:
    """블록 안에서만 지금 도시를 바꾼다(시험용).

    같은 프로세스의 모든 스레드에 적용된다. 새로 시작하는 프로세스(spawn)에는 전달되지 않고 그
    프로세스는 환경변수를 다시 읽는다.
    """
    _overrides.append(profile)
    try:
        yield profile
    finally:
        _overrides.pop()

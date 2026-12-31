"""지금 도시: `CHIGIS_REGION`을 처음 한 번 읽고, 시험에서는 `use`로 바꾼다."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from chigis import region
from chigis.region import active
from tests.region.support import SIHEOM


@pytest.fixture
def unread(monkeypatch: pytest.MonkeyPatch) -> None:
    """아직 아무 도시도 읽지 않은 상태. 시험이 끝나면 원래대로 돌린다."""
    monkeypatch.setattr(active, "_loaded", None)


@pytest.mark.usefixtures("unread")
def test_gyeongju_is_the_default() -> None:
    assert region.current() == region.load_region("gyeongju")


@pytest.mark.usefixtures("unread")
def test_an_empty_value_means_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHIGIS_REGION", "  ")

    assert region.current().names.ko == "경주시"


@pytest.mark.usefixtures("unread")
def test_the_environment_variable_is_read_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHIGIS_REGION", "gyeongju")
    first = region.current()
    monkeypatch.setenv("CHIGIS_REGION", "nowhere")

    assert region.current() is first


@pytest.mark.usefixtures("unread")
def test_an_unknown_name_stops_and_names_the_choices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHIGIS_REGION", "nowhere")

    with pytest.raises(region.RegionError, match=r"'nowhere'\. 쓸 수 있는 이름: gyeongju"):
        region.current()


def test_use_changes_the_city_only_inside_the_block() -> None:
    before = region.current()

    with region.use(SIHEOM) as given:
        assert given is SIHEOM
        assert region.current() is SIHEOM
        with region.use(before):
            assert region.current() is before
        assert region.current() is SIHEOM

    assert region.current() is before


def test_use_restores_the_city_after_an_error() -> None:
    before = region.current()

    with pytest.raises(RuntimeError, match="중단"), region.use(SIHEOM):
        raise RuntimeError("중단")

    assert region.current() is before


def test_use_reaches_worker_threads() -> None:
    # `risk.proximity`가 스레드로 계산한다.
    with region.use(SIHEOM), ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(region.current).result() is SIHEOM

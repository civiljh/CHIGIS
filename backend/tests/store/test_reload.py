"""다시 만든 결과를 새로 읽고, 동시 요청에서는 한 번만 읽는지 확인한다(시험용 인공 값)."""

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from chigis.store import AnalysisSnapshot, AnalysisStore, DataNotReadyError
from chigis.store import loader as loader_module
from tests.store import support


def test_the_result_is_read_only_when_it_is_first_needed(tmp_path: Path) -> None:
    store = AnalysisStore(tmp_path)
    support.build_world(tmp_path)

    assert store.current().analysis.analysis_id == support.DEFAULT_ID


def test_the_same_result_is_reused(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)

    assert store.current() is store.current()


def test_a_rebuilt_result_is_read_again(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    old = store.current()
    support.build_world(
        tmp_path,
        support.World(analysis_id="R1-test000002", overrides={(1, 1): {"risk_score": 77.7}}),
    )

    new = store.current()

    assert new.analysis.analysis_id == "R1-test000002"
    assert new.cell(support.cell_id(1, 1)).risk_score == pytest.approx(77.7)
    # 이미 받은 스냅샷은 그대로라 한 요청 안에서 두 결과가 섞이지 않는다.
    assert old.analysis.analysis_id == support.DEFAULT_ID
    assert old.cell(support.cell_id(1, 1)).risk_score != new.cell(support.cell_id(1, 1)).risk_score


def test_a_rewritten_manifest_with_the_same_analysis_id_is_read_again(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    first = store.current()
    support.build_world(tmp_path, support.World(created_at="2026-12-23T00:00:00Z"))

    assert store.current() is not first
    assert store.current().analysis.created_at.day == 23


def test_a_removed_manifest_stops_serving_the_old_result(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    store.current()
    (tmp_path / "build" / "manifest.json").unlink()

    with pytest.raises(DataNotReadyError):
        store.current()


def test_the_result_returns_after_the_manifest_is_back(tmp_path: Path) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    store.current()
    manifest = tmp_path / "build" / "manifest.json"
    content = manifest.read_bytes()
    manifest.unlink()
    with pytest.raises(DataNotReadyError):
        store.current()
    manifest.write_bytes(content)

    assert store.current().analysis.analysis_id == support.DEFAULT_ID


def _count_loads(monkeypatch: pytest.MonkeyPatch, delay: float = 0.0) -> Callable[[], int]:
    calls: list[int] = []
    real = loader_module.load_snapshot

    def counting(*args: Any, **kwargs: Any) -> AnalysisSnapshot:
        calls.append(1)
        time.sleep(delay)
        return real(*args, **kwargs)

    monkeypatch.setattr(loader_module, "load_snapshot", counting)
    return lambda: len(calls)


def test_simultaneous_requests_read_the_result_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    loads = _count_loads(monkeypatch, delay=0.2)
    barrier = threading.Barrier(8)

    def request(_: int) -> AnalysisSnapshot:
        barrier.wait(timeout=10)
        return store.current()

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(request, range(8)))

    assert loads() == 1
    assert all(result is results[0] for result in results)


def test_a_failed_result_is_not_read_again_until_something_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    support.build_world(tmp_path)
    path = tmp_path / "build" / "tiles" / "grid.pmtiles"
    good = path.read_bytes()
    path.write_bytes(good + b" ")
    store = AnalysisStore(tmp_path)
    loads = _count_loads(monkeypatch)

    with caplog.at_level(logging.ERROR):
        for _ in range(5):
            with pytest.raises(DataNotReadyError):
                store.current()

    assert loads() == 1
    assert len([r for r in caplog.records if r.levelno >= logging.ERROR]) == 1

    path.write_bytes(good)

    assert store.current().analysis.analysis_id == support.DEFAULT_ID
    assert loads() == 2


def test_simultaneous_requests_for_a_broken_result_read_it_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    support.build_world(tmp_path)
    path = tmp_path / "build" / "features.parquet"
    path.write_bytes(path.read_bytes() + b" ")
    store = AnalysisStore(tmp_path)
    loads = _count_loads(monkeypatch, delay=0.1)
    barrier = threading.Barrier(6)

    def request(_: int) -> str:
        barrier.wait(timeout=10)
        try:
            store.current()
        except DataNotReadyError:
            return "not ready"
        return "ready"

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(request, range(6)))

    assert results == ["not ready"] * 6
    assert loads() == 1


def test_a_file_that_could_not_be_opened_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """파일 잠금처럼 파일이 바뀌지 않아도 다음에 성공할 수 있는 실패는 기억하지 않는다."""
    support.build_world(tmp_path)
    store = AnalysisStore(tmp_path)
    real = Path.read_bytes
    failures = [PermissionError("잠긴 파일")]

    def flaky(path: Path) -> bytes:
        if path.name == "grid.pmtiles" and failures:
            raise failures.pop()
        return real(path)

    monkeypatch.setattr(Path, "read_bytes", flaky)

    with pytest.raises(DataNotReadyError):
        store.current()

    assert store.current().analysis.analysis_id == support.DEFAULT_ID

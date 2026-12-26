"""도엽 읽기를 프로세스에 나눈다.

`--jobs`가 몇이든 결과가 같아야 하므로 작업이 하나여도 새 프로세스(spawn)에서, 선형대수
라이브러리를 한 갈래로 하여 계산한다. 도엽은 프로세스마다 하나씩 읽어 메모리를 덜 쓴다.
"""

import multiprocessing
import os
import queue
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from contextlib import contextmanager
from dataclasses import dataclass
from multiprocessing.queues import Queue
from pathlib import Path
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.histmap.build import load_gray
from chigis.histmap.sheets import Sheet
from chigis.oldmap.assets import Weights
from chigis.oldmap.errors import OldmapError
from chigis.oldmap.reading import ReadSettings, SheetRead, read_sheet

_THREAD_VARIABLES: Final = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")

Message = tuple[int, int, int]
"""(도엽 차례, 읽은 조각, 모든 조각)."""


@dataclass(frozen=True, eq=False)
class SheetRequest:
    path: Path
    sheet: Sheet
    pixels: NDArray[np.float64]
    """이 도엽에 있는 칸 가운데의 화소 (N, 2)."""


@dataclass(frozen=True, eq=False)
class _Worker:
    weights: Weights
    settings: ReadSettings
    messages: "Queue[Message]"


_worker: _Worker | None = None


def _initialize(weights: Weights, settings: ReadSettings, messages: "Queue[Message]") -> None:
    global _worker
    _worker = _Worker(weights, settings, messages)


def _read(number: int, request: SheetRequest) -> SheetRead:
    worker = _worker
    if worker is None:
        raise RuntimeError("작업 프로세스가 준비되지 않았습니다.")
    return read_sheet(
        load_gray(request.path, request.sheet),
        worker.weights,
        request.pixels,
        worker.settings,
        progress=lambda done, total: worker.messages.put((number, done, total)),
    )


@contextmanager
def _one_thread() -> Iterator[None]:
    """새로 만드는 프로세스가 물려받을 환경 변수. 끝나면 되돌린다."""
    before = {name: os.environ.get(name) for name in _THREAD_VARIABLES}
    os.environ.update(dict.fromkeys(_THREAD_VARIABLES, "1"))
    try:
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _drain(messages: "Queue[Message]", progress: Callable[[int, int, int], None]) -> None:
    while True:
        try:
            progress(*messages.get_nowait())
        except queue.Empty:
            return


def read_sheets(
    requests: Sequence[SheetRequest],
    weights: Weights,
    settings: ReadSettings,
    jobs: int,
    progress: Callable[[int, int, int], None],
) -> list[SheetRead]:
    """요청마다 읽은 결과(요청과 같은 차례). 한 도엽이 실패하면 남은 것은 시작하지 않는다."""
    if jobs < 1:
        raise ValueError("작업 수는 1 이상이어야 합니다.")
    context = multiprocessing.get_context("spawn")
    with _one_thread():
        messages: Queue[Message] = context.Queue()
        try:
            with ProcessPoolExecutor(
                max_workers=min(jobs, max(len(requests), 1)),
                mp_context=context,
                initializer=_initialize,
                initargs=(weights, settings, messages),
            ) as pool:
                futures = [pool.submit(_read, i, request) for i, request in enumerate(requests)]
                pending = set(futures)
                while pending:
                    done, pending = wait(pending, timeout=0.2)
                    _drain(messages, progress)
                    failed = next((f for f in done if f.exception() is not None), None)
                    if failed is not None:
                        for future in pending:
                            future.cancel()
                        failed.result()
            _drain(messages, progress)
            return [future.result() for future in futures]
        except BrokenProcessPool as error:
            raise OldmapError(
                "도엽을 읽던 프로세스가 갑자기 끝났습니다. 메모리가 모자랄 수 있습니다. "
                "`--jobs`를 줄여 다시 실행하세요."
            ) from error
        finally:
            messages.close()

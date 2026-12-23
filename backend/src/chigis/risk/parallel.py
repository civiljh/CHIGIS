"""반복 계산을 여러 프로세스로 나눈다.

거리표는 크므로 임시 파일(.npy)로 한 번 쓰고 작업마다 메모리 매핑해 함께 읽는다. 작업 프로세스는
`spawn`으로 새로 시작하며, 수치 라이브러리의 내부 스레드를 1개로 제한해 작업 수만큼만 코어를 쓴다.
반복마다 필요한 난수는 호출하는 쪽이 미리 뽑아 두므로 나누는 방식과 관계없이 결과가 같다.
"""

import multiprocessing
import os
import tempfile
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from chigis.risk.score import ScoringData

Float32Array = NDArray[np.float32]

_THREAD_VARIABLES: Final = (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
_DISTANCE_FILE: Final = "distance.npy"


@dataclass(frozen=True)
class _Job:
    data: ScoringData
    run: Callable[[ScoringData, Any, int], Float32Array]
    extra: Any


# 작업 프로세스마다 한 번 채운다.
_worker_jobs: list[_Job] = []


@contextmanager
def _single_threaded_libraries() -> Iterator[None]:
    """자식 프로세스가 물려받도록 환경변수를 잠시 바꾼다."""
    before = {name: os.environ.get(name) for name in _THREAD_VARIABLES}
    os.environ.update({name: "1" for name in _THREAD_VARIABLES})
    try:
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _start_worker(
    data: ScoringData,
    distance_path: str,
    run: Callable[[ScoringData, Any, int], Float32Array],
    extra: Any,
) -> None:
    distance = np.load(distance_path, mmap_mode="r")
    _worker_jobs[:] = [_Job(replace(data, distance=distance), run, extra)]


def _stack(job: _Job, block: range) -> Float32Array:
    return np.stack([job.run(job.data, job.extra, index) for index in block])


def _run_block(block: range) -> tuple[int, Float32Array]:
    return block.start, _stack(_worker_jobs[0], block)


def _blocks(count: int, size: int) -> list[range]:
    return [range(start, min(start + size, count)) for start in range(0, count, size)]


def run_repeated[Extra](
    data: ScoringData,
    run: Callable[[ScoringData, Extra, int], Float32Array],
    extra: Extra,
    count: int,
    jobs: int,
    progress: Callable[[int], None] | None = None,
    block_size: int = 25,
) -> Float32Array:
    """`run(data, extra, i)`를 i = 0..count−1에 대해 계산해 (count, 격자 수) 배열로 돌려준다.

    `run`은 다른 프로세스로 넘기므로 모듈 최상위 함수여야 한다. `jobs`가 1이면 이 프로세스에서
    계산한다. `progress`는 끝난 반복 수를 받는다.
    """
    results = np.empty((count, data.cell_count), dtype=np.float32)
    done = 0

    def store(start: int, block: Float32Array) -> None:
        nonlocal done
        results[start : start + block.shape[0]] = block
        done += block.shape[0]
        if progress is not None:
            progress(done)

    if jobs <= 1 or count <= 1:
        job = _Job(data, run, extra)
        for block in _blocks(count, block_size):
            store(block.start, _stack(job, block))
        return results

    with tempfile.TemporaryDirectory(prefix="chigis-risk-") as folder:
        distance_path = Path(folder) / _DISTANCE_FILE
        np.save(distance_path, data.distance)
        empty = replace(data, distance=np.empty((0, 0), dtype=np.float32))
        with (
            _single_threaded_libraries(),
            ProcessPoolExecutor(
                max_workers=min(jobs, count),
                mp_context=multiprocessing.get_context("spawn"),
                initializer=_start_worker,
                initargs=(empty, str(distance_path), run, extra),
            ) as pool,
        ):
            for start, values in pool.map(_run_block, _blocks(count, block_size)):
                store(start, values)
    return results

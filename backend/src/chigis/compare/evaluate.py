"""블록을 하나씩 빼고 다시 계산해 지금 방식과 모델을 같은 조건으로 평가한다.

`risk.validation`과 같은 함수(`removed_sites`, `type_parts`, `combine`, `captured_by_site`)를 쓰고,
모델은 요소 값 가운데 환경 유사도의 백분위만 바꾼 `TypeParts`로 같은 `combine`을 부른다. 근접도,
입지 규칙, 유형 가중치, 백분위 함수는 지금 것을 그대로 쓴다. 환경 요소를 쓰지 않는 유형(표본이 적은
유형)은 모델도 쓰지 않는다.

블록 하나의 계산은 `Task` 하나이고, `--jobs`가 1보다 크면 프로세스로 나눈다. 난수열은 (난수
시작값, 완충, 블록, 유형, 모델)로 정하므로 나누는 방식과 결과가 무관하다.
"""

import multiprocessing
import os
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.compare.errors import CompareError
from chigis.compare.models import boost_values, forest_values, ranked
from chigis.compare.params import (
    MODEL_NUMBERS,
    SENSITIVITY_BUFFER_M,
    Candidate,
    ForestSettings,
    ModelKey,
    Plan,
)
from chigis.compare.sampling import (
    Land,
    background_rows,
    boost_training,
    forest_training,
    heritage_cells,
)
from chigis.risk.heritage_types import TYPE_ORDER, HeritageType
from chigis.risk.params import TOP_AREA_PERCENTS, VALIDATION_BUFFERS_M, Component
from chigis.risk.score import ScoringData, TypeParts, combine, type_parts
from chigis.risk.sites import SiteSet
from chigis.risk.validation import (
    ENVIRONMENT_ONLY,
    FULL,
    METHOD_COMPONENTS,
    Estimate,
    captured_by_site,
    estimate,
    removed_sites,
)

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
Progress = Callable[[str], None]

# 비교하는 두 방법: 환경 요소만 바꾼 전체 지수, 환경 요소만 쓴 점수
METHODS: Final = (FULL, ENVIRONMENT_ONLY)

_THREAD_VARIABLES: Final = (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
_DISTANCE_FILE: Final = "distance.npy"


@dataclass(frozen=True, eq=False)
class Context:
    """모든 블록 계산이 함께 쓰는 고정 자료. 작업 프로세스로 넘긴다."""

    data: ScoringData
    sites: SiteSet
    land: Land
    blocks: IntArray  # 유산마다 블록 번호(`risk.validation.block_index`)

    @property
    def block_count(self) -> int:
        return int(self.blocks.max()) + 1


@dataclass(frozen=True)
class Task:
    """블록 하나를 빼고 계산한다. `candidates`가 비어 있으면 지금 방식만 본다."""

    buffer_m: int
    block: int
    candidates: tuple[Candidate, ...] = ()
    ensemble: bool = False  # 랜덤 포레스트와 XGBoost의 평균도 낸다


@dataclass(frozen=True, eq=False)
class Fold:
    """평가한 유산(블록의 유산)마다, 결과 이름 → 방법 → 상위 면적에 들어온 몫."""

    buffer_m: int
    block: int
    evaluated: IntArray
    captured: Mapping[str, Mapping[str, FloatArray]]


# --- 점수 ---------------------------------------------------------------------------------------


def with_environment(
    parts: Mapping[HeritageType, TypeParts], environment: Mapping[HeritageType, FloatArray]
) -> dict[HeritageType, TypeParts]:
    """환경 요소의 백분위만 바꾼 새 `TypeParts`. 구간별 표는 모델 값과 맞지 않아 비운다."""
    replaced: dict[HeritageType, TypeParts] = {}
    for kind, part in parts.items():
        if kind in environment:
            percentiles = {**part.percentiles, Component.ENVIRONMENT: environment[kind]}
            replaced[kind] = replace(part, percentiles=percentiles, tables=None)
        else:
            replaced[kind] = part
    return replaced


def captured_by_method(
    parts: Mapping[HeritageType, TypeParts], sites: SiteSet, evaluated: IntArray
) -> dict[str, FloatArray]:
    """`risk.validation.evaluate_fold`와 같은 계산을 두 방법에 대해 한다."""
    result: dict[str, FloatArray] = {}
    for method in METHODS:
        overall = combine(parts, use=METHOD_COMPONENTS[method]).overall
        result[method] = (
            np.zeros((evaluated.size, len(TOP_AREA_PERCENTS)), dtype=np.float64)
            if overall is None
            else captured_by_site(overall, sites, evaluated)
        )
    return result


def _environment_kinds(parts: Mapping[HeritageType, TypeParts]) -> list[tuple[int, HeritageType]]:
    """환경 요소를 쓰는 유형과 그 번호(난수열을 정하는 데 쓴다)."""
    return [
        (number, kind)
        for number, kind in enumerate(TYPE_ORDER)
        if kind in parts and Component.ENVIRONMENT in parts[kind].percentiles
    ]


def environment_values(
    context: Context,
    candidate: Candidate,
    task: Task,
    multiplicity: FloatArray,
    eligible: IntArray,
    parts: Mapping[HeritageType, TypeParts],
) -> dict[HeritageType, FloatArray]:
    """유형마다 모델을 학습해 육지 격자의 백분위를 구한다."""
    values: dict[HeritageType, FloatArray] = {}
    for number, kind in _environment_kinds(parts):
        heritage = heritage_cells(context.data, context.sites, multiplicity, kind)
        if heritage is None:  # 남은 유산이 없는 유형은 `parts`에도 없다.
            raise CompareError(f"{kind.value}: 점수 요소는 있는데 남은 유산이 없습니다.")
        entropy = [
            candidate.seed,
            task.buffer_m,
            task.block,
            number,
            MODEL_NUMBERS[candidate.model],
        ]
        sample_seed, model_seed = np.random.SeedSequence(entropy).spawn(2)
        generator = np.random.default_rng(sample_seed)
        random_state = int(model_seed.generate_state(1)[0] % 2**31)
        inputs = context.land.inputs
        settings = candidate.settings
        if isinstance(settings, ForestSettings):
            training = forest_training(heritage, eligible, settings, generator)
            raw = forest_values(inputs, training, settings, heritage.site_count, random_state)
        else:
            training = boost_training(heritage, eligible, settings, generator)
            raw = boost_values(inputs, training, settings, random_state)
        values[kind] = ranked(raw)
    return values


def run_task(context: Context, task: Task) -> Fold:
    """블록의 유산(과 완충 안의 유산)을 뺀 채 다시 계산해 블록의 유산을 평가한다."""
    sites = context.sites
    held = context.blocks == task.block
    removed = removed_sites(held, sites.rep_x, sites.rep_y, task.buffer_m)
    multiplicity = (~removed).astype(np.float64)
    evaluated = np.flatnonzero(held)
    parts = type_parts(context.data, multiplicity)
    if not task.candidates:
        current = {ModelKey.CURRENT.value: captured_by_method(parts, sites, evaluated)}
        return Fold(task.buffer_m, task.block, evaluated, current)

    eligible = background_rows(context.land, sites.rep_x[held], sites.rep_y[held], task.buffer_m)
    values: dict[str, dict[HeritageType, FloatArray]] = {}
    captured: dict[str, dict[str, FloatArray]] = {}
    for candidate in task.candidates:
        values[candidate.key] = environment_values(
            context, candidate, task, multiplicity, eligible, parts
        )
        captured[candidate.key] = captured_by_method(
            with_environment(parts, values[candidate.key]), sites, evaluated
        )
    if task.ensemble:
        forest = values[ModelKey.RANDOM_FOREST.value]
        boost = values[ModelKey.XGBOOST.value]
        mean = {kind: ranked((forest[kind] + boost[kind]) / 2) for kind in forest}
        captured[ModelKey.ENSEMBLE.value] = captured_by_method(
            with_environment(parts, mean), sites, evaluated
        )
    return Fold(task.buffer_m, task.block, evaluated, captured)


# --- 일감 ---------------------------------------------------------------------------------------


def current_tasks(block_count: int) -> list[Task]:
    """지금 방식만 보는 일감(완충 다섯 가지 × 블록)."""
    return [
        Task(buffer_m, block) for buffer_m in VALIDATION_BUFFERS_M for block in range(block_count)
    ]


def model_tasks(block_count: int, plan: Plan) -> list[Task]:
    """모델 일감. 완충 다섯 가지의 기본 모델, 그리고 1km 완충의 민감도."""
    tasks = [
        Task(buffer_m, block, plan.base_candidates, ensemble=True)
        for buffer_m in VALIDATION_BUFFERS_M
        for block in range(block_count)
    ]
    tasks += [
        Task(SENSITIVITY_BUFFER_M, block, (candidate,))
        for candidate in plan.sensitivity
        for block in range(block_count)
    ]
    return tasks


# --- 프로세스 나누기 ----------------------------------------------------------------------------


@contextmanager
def _single_threaded_libraries() -> Iterator[None]:
    """자식 프로세스가 물려받도록 수치 라이브러리의 스레드 수를 잠시 1로 둔다."""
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


# 작업 프로세스마다 한 번 채운다.
_worker_context: list[Context] = []


def _start_worker(context: Context, distance_path: str) -> None:
    distance = np.load(distance_path, mmap_mode="r")
    _worker_context[:] = [replace(context, data=replace(context.data, distance=distance))]


def _run_in_worker(task: Task) -> Fold:
    return run_task(_worker_context[0], task)


def run_tasks(
    context: Context,
    tasks: Sequence[Task],
    jobs: int,
    progress: Callable[[int], None] | None = None,
) -> list[Fold]:
    """일감을 차례로 계산한다. 결과의 순서는 `tasks`의 순서다. `progress`는 끝난 수를 받는다."""
    folds: list[Fold] = []

    def store(fold: Fold) -> None:
        folds.append(fold)
        if progress is not None:
            progress(len(folds))

    if jobs <= 1 or len(tasks) <= 1:
        for task in tasks:
            store(run_task(context, task))
        return folds
    with tempfile.TemporaryDirectory(prefix="chigis-compare-") as folder:
        distance_path = Path(folder) / _DISTANCE_FILE
        np.save(distance_path, context.data.distance)
        empty = replace(
            context,
            data=replace(context.data, distance=np.empty((0, 0), dtype=np.float32)),
        )
        with (
            _single_threaded_libraries(),
            ProcessPoolExecutor(
                max_workers=min(jobs, len(tasks)),
                mp_context=multiprocessing.get_context("spawn"),
                initializer=_start_worker,
                initargs=(empty, str(distance_path)),
            ) as pool,
        ):
            for fold in pool.map(_run_in_worker, tasks):
                store(fold)
    return folds


# --- 블록 결과를 모은다 -------------------------------------------------------------------------


def site_values(
    folds: Sequence[Fold], buffer_m: int, key: str, method: str, site_count: int
) -> FloatArray:
    """유산마다(행) 자기 블록이 빠졌을 때의 몫. 모든 유산이 정확히 한 번 평가되어야 한다."""
    values = np.zeros((site_count, len(TOP_AREA_PERCENTS)), dtype=np.float64)
    filled = np.zeros(site_count, dtype=np.int64)
    for fold in folds:
        if fold.buffer_m == buffer_m and key in fold.captured:
            values[fold.evaluated] = fold.captured[key][method]
            filled[fold.evaluated] += 1
    if not (filled == 1).all():
        raise CompareError(f"완충 {buffer_m}m, {key}: 평가되지 않았거나 두 번 평가된 유산이 있다.")
    return values


def estimate_for(
    folds: Sequence[Fold], context: Context, buffer_m: int, key: str, method: str
) -> Estimate:
    """비율과 블록 복원 추출 결과. 같은 블록 번호를 쓰므로 모델 사이의 추출은 짝지어진다."""
    values = site_values(folds, buffer_m, key, method, len(context.sites))
    return estimate(values, context.blocks)

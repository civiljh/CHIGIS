"""환경 유사도를 임베딩 분류기의 값으로 바꿔 지금 방식과 같은 조건으로 평가한다(ADR-0011).

블록 하나(완충, 블록)마다 지금 방식의 요소를 다시 계산하고, 환경 요소를 쓰는 유형마다 둘레 값과
자기 값의 분류기를 하나씩 학습해 환경 유사도의 백분위만 바꾼다. 평가, 블록 복원 추출, 채택 기준은
모델 비교(`chigis.compare`)와 같다.

- 학습 줄: 남은 유산 격자 전부와 배경 10,000칸(비복원). 뽑는 방법은 MODEL-001의 XGBoost와 같다.
- 가중치: 유산 쪽과 배경 쪽의 합을 모두 남은 유산의 가중치 합(몰림을 보정한 유산 수)으로 맞춘다.
- 목적함수: Σ 가중치 × 손실 + ½‖w‖²(절편에는 벌점 없음). scikit-learn 1.10의 `alpha=1.0`이다.
- 난수: `SeedSequence([시작값, 완충, 블록, 유형 번호, 모델 번호])`의 첫째 자식으로 배경을 뽑는다.

`--jobs`가 달라도 결과가 같도록, 1이어도 수치 라이브러리의 스레드를 1개로 둔 작업 프로세스에서
계산한다. `scikit-learn`은 학습할 때만 가져온다.
"""

import multiprocessing
import os
import tempfile
import warnings
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

import numpy as np
from numpy.typing import NDArray

from chigis.compare.evaluate import Context, Fold, captured_by_method, with_environment
from chigis.compare.models import ranked
from chigis.compare.params import BOOST, ModelKey
from chigis.compare.sampling import HeritageCells, background_rows, boost_training, heritage_cells
from chigis.embedding.errors import EmbeddingError
from chigis.risk.heritage_types import TYPE_ORDER, HeritageType
from chigis.risk.params import RANDOM_SEED, VALIDATION_BUFFERS_M, Component
from chigis.risk.score import TypeParts, type_parts
from chigis.risk.validation import removed_sites

RING: Final = "ring"
OWN: Final = "own"
FEATURE_KEYS: Final = (RING, OWN)
# 난수열을 정하는 수. 모델 비교의 1·2와 겹치지 않는다.
MODEL_NUMBERS: Final = {RING: 3, OWN: 4}

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]
BoolArray = NDArray[np.bool_]
Progress = Callable[[int, int], None]


@dataclass(frozen=True)
class ClassifierSettings:
    """로지스틱 회귀의 고정 설정. 허용 오차와 반복 수는 수렴이 확실하도록 잡았다."""

    alpha: float = 1.0
    tol: float = 1e-8
    max_iter: int = 10_000
    background_samples: int = BOOST.background_samples


@dataclass(frozen=True, eq=False)
class Data:
    """모든 블록 계산이 함께 쓰는 고정 자료. 특징은 육지 격자 기준으로 표준화한 것이다."""

    context: Context
    features: Mapping[str, FloatArray]


def standardize(features: FloatArray) -> FloatArray:
    """모든 육지 격자의 평균·표준편차로 표준화한다."""
    deviation = features.std(axis=0)
    if not (deviation > 0).all():
        raise EmbeddingError("값이 하나뿐인 임베딩 축이 있어 표준화할 수 없습니다.")
    return np.asarray((features - features.mean(axis=0)) / deviation, dtype=np.float64)


def training_weights(heritage_weights: FloatArray, background: int) -> FloatArray:
    """유산 줄은 몰림 보정 가중치 그대로, 배경 줄은 합이 유산 쪽과 같게 똑같이 나눈 값."""
    total = float(heritage_weights.sum())
    return np.concatenate([heritage_weights, np.full(background, total / background)])


def fit_classifier(
    inputs: FloatArray, is_heritage: BoolArray, weight: FloatArray, settings: ClassifierSettings
) -> Any:
    """Σ 가중치 × 손실 + ½·alpha·‖w‖²을 가장 작게 하는 로지스틱 회귀. 수렴하지 않으면 오류다."""
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression

    model = LogisticRegression(
        alpha=settings.alpha,
        solver="lbfgs",
        fit_intercept=True,
        tol=settings.tol,
        max_iter=settings.max_iter,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        try:
            model.fit(inputs, is_heritage, sample_weight=weight)
        except ConvergenceWarning as warning:
            raise EmbeddingError(f"로지스틱 회귀가 수렴하지 않았습니다: {warning}") from warning
    return model


def sample_generator(buffer_m: int, block: int, number: int, key: str) -> np.random.Generator:
    """(시작값, 완충, 블록, 유형 번호, 모델 번호)로 정하는 배경 추출의 난수열."""
    entropy = [RANDOM_SEED, buffer_m, block, number, MODEL_NUMBERS[key]]
    first, _ = np.random.SeedSequence(entropy).spawn(2)
    return np.random.default_rng(first)


def train_rows(
    heritage: HeritageCells,
    eligible: IntArray,
    settings: ClassifierSettings,
    generator: np.random.Generator,
) -> tuple[IntArray, BoolArray, FloatArray]:
    """학습에 쓰는 격자의 행 번호, 유산 여부, 가중치."""
    sampling = replace(BOOST, background_samples=settings.background_samples)
    training = boost_training(heritage, eligible, sampling, generator)
    background = training.rows.size - heritage.rows.size
    return training.rows, training.is_heritage, training_weights(heritage.weights, background)


def environment_values(
    data: Data,
    key: str,
    buffer_m: int,
    block: int,
    multiplicity: FloatArray,
    eligible: IntArray,
    parts: Mapping[HeritageType, TypeParts],
    settings: ClassifierSettings,
) -> dict[HeritageType, FloatArray]:
    """환경 요소를 쓰는 유형마다 분류기를 학습해 모든 육지 격자의 백분위를 구한다."""
    features = data.features[key]
    values: dict[HeritageType, FloatArray] = {}
    for number, kind in enumerate(TYPE_ORDER):
        if kind not in parts or Component.ENVIRONMENT not in parts[kind].percentiles:
            continue
        heritage = heritage_cells(data.context.data, data.context.sites, multiplicity, kind)
        if heritage is None:  # 남은 유산이 없는 유형은 `parts`에도 없다.
            raise EmbeddingError(f"{kind.value}: 점수 요소는 있는데 남은 유산이 없습니다.")
        generator = sample_generator(buffer_m, block, number, key)
        rows, is_heritage, weight = train_rows(heritage, eligible, settings, generator)
        model = fit_classifier(features[rows], is_heritage, weight, settings)
        # 확률로 바꾸지 않은 점수를 순위로만 쓴다(순서는 같고 1에 몰려 겹치지 않는다).
        values[kind] = ranked(model.decision_function(features))
    return values


def run_fold(data: Data, buffer_m: int, block: int, settings: ClassifierSettings) -> Fold:
    """블록의 유산(과 완충 안의 유산)을 뺀 채 세 방법을 평가한다."""
    context = data.context
    sites = context.sites
    held = context.blocks == block
    removed = removed_sites(held, sites.rep_x, sites.rep_y, buffer_m)
    multiplicity = (~removed).astype(np.float64)
    evaluated = np.flatnonzero(held)
    parts = type_parts(context.data, multiplicity)
    captured = {ModelKey.CURRENT.value: captured_by_method(parts, sites, evaluated)}
    eligible = background_rows(context.land, sites.rep_x[held], sites.rep_y[held], buffer_m)
    for key in FEATURE_KEYS:
        values = environment_values(
            data, key, buffer_m, block, multiplicity, eligible, parts, settings
        )
        captured[key] = captured_by_method(with_environment(parts, values), sites, evaluated)
    return Fold(buffer_m, block, evaluated, captured)


# --- 프로세스 나누기 -----------------------------------------------------------------------------

_THREAD_VARIABLES: Final = (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
_DISTANCE_FILE: Final = "distance.npy"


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
_worker: list[tuple[Data, ClassifierSettings]] = []


def _start_worker(context: Context, folder: str, settings: ClassifierSettings) -> None:
    distance = np.load(Path(folder) / _DISTANCE_FILE, mmap_mode="r")
    features = {key: np.load(Path(folder) / f"{key}.npy", mmap_mode="r") for key in FEATURE_KEYS}
    whole = replace(context, data=replace(context.data, distance=distance))
    _worker[:] = [(Data(whole, features), settings)]


def _run_in_worker(task: tuple[int, int]) -> Fold:
    data, settings = _worker[0]
    return run_fold(data, task[0], task[1], settings)


def run_folds(
    data: Data,
    settings: ClassifierSettings,
    jobs: int,
    progress: Progress | None = None,
) -> list[Fold]:
    """완충 다섯 가지 × 블록을 작업 프로세스 `jobs`개로 나눠 계산한다. 순서는 일감 순서다."""
    context = data.context
    tasks = [
        (buffer_m, block)
        for buffer_m in VALIDATION_BUFFERS_M
        for block in range(context.block_count)
    ]
    folds: list[Fold] = []
    with tempfile.TemporaryDirectory(prefix="chigis-embedding-") as folder:
        np.save(Path(folder) / _DISTANCE_FILE, context.data.distance)
        for key in FEATURE_KEYS:
            np.save(Path(folder) / f"{key}.npy", data.features[key])
        empty = replace(
            context,
            data=replace(context.data, distance=np.empty((0, 0), dtype=np.float32)),
        )
        with (
            _single_threaded_libraries(),
            ProcessPoolExecutor(
                max_workers=max(1, min(jobs, len(tasks))),
                mp_context=multiprocessing.get_context("spawn"),
                initializer=_start_worker,
                initargs=(empty, folder, settings),
            ) as pool,
        ):
            for fold in pool.map(_run_in_worker, tasks):
                folds.append(fold)
                if progress is not None:
                    progress(len(folds), len(tasks))
    return folds

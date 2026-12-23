"""예측 불확실성 (ADR-0004): 가정을 바꿔 다시 계산했을 때 종합 점수가 흔들리는 폭.

반복마다 요소 비중(디리클레 4, 4, 4), 감쇠 거리(1–4km 로그 균등), 가상 표본 크기 α(2–10 균등),
유산 표본(유형 안에서 복원 추출)을 바꿔 위험도와 같은 계산(`score`)을 다시 하고, 격자별 종합
점수의 상위 10%와 하위 10%의 차이(P90 − P10)를 저장한다. 위험도·신뢰도와 별개의 값이며, 자료에
없는 유산 때문에 생기는 불확실성은 담지 못한다.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final

import numpy as np
from numpy.typing import NDArray

from chigis.risk.errors import RiskComputationError
from chigis.risk.heritage_types import TYPE_ORDER, HeritageType
from chigis.risk.levels import to_stored_score
from chigis.risk.parallel import run_repeated
from chigis.risk.params import (
    ALPHA_RANGE,
    COMPONENT_ORDER,
    DECAY_RANGE_M,
    DIRICHLET_CONCENTRATION,
    MAX_JOBS,
    RANDOM_SEED,
    SPREAD_HIGH_PERCENT,
    SPREAD_LOW_PERCENT,
    UNCERTAINTY_RUNS,
)
from chigis.risk.score import ScoringData, combine, overall_score, type_parts

FloatArray = NDArray[np.float64]
Float32Array = NDArray[np.float32]

# 분위수를 한 번에 구하는 격자 수. 작업 배열이 커지지 않게 나눠 계산한다.
_SPREAD_CHUNK_CELLS: Final = 8192


@dataclass(frozen=True, eq=False)
class Assumptions:
    """반복에 쓸 난수. 계산을 시작하기 전에 모두 뽑아 둔다."""

    mix: FloatArray  # (반복 수, 3): 환경, 근접, 규칙 비중
    decay_m: FloatArray  # (반복 수,)
    alpha: FloatArray  # (반복 수,)
    multiplicity: NDArray[np.int16]  # (반복 수, 유산 수): 복원 추출에서 뽑힌 횟수

    @property
    def runs(self) -> int:
        return int(self.decay_m.size)


def draw_assumptions(
    type_slices: Mapping[HeritageType, slice],
    site_count: int,
    runs: int,
    seed: int = RANDOM_SEED,
) -> Assumptions:
    """난수 시작값 하나에서 비중, 감쇠 거리, α, 유산 뽑기를 정해진 순서로 뽑는다."""
    if runs < 1:
        raise RiskComputationError("불확실성 반복 횟수는 1 이상이어야 합니다.")
    generator = np.random.default_rng(seed)
    mix = generator.dirichlet(DIRICHLET_CONCENTRATION, size=runs)
    low, high = DECAY_RANGE_M
    decay_m = np.exp(generator.uniform(np.log(low), np.log(high), size=runs))
    alpha = generator.uniform(*ALPHA_RANGE, size=runs)
    multiplicity = np.zeros((runs, site_count), dtype=np.int16)
    for kind in TYPE_ORDER:
        span = type_slices[kind]
        size = span.stop - span.start
        if size == 0:
            continue
        draws = generator.integers(0, size, size=(runs, size))
        for run in range(runs):
            multiplicity[run, span] = np.bincount(draws[run], minlength=size)
    return Assumptions(mix, decay_m, alpha, multiplicity)


def score_under(data: ScoringData, assumptions: Assumptions, run: int) -> Float32Array:
    """`run`번째 가정으로 계산한 종합 점수. 작업 프로세스에서도 이 함수를 부른다."""
    parts = type_parts(
        data,
        assumptions.multiplicity[run].astype(np.float64),
        float(assumptions.decay_m[run]),
        float(assumptions.alpha[run]),
    )
    mix = {component: float(assumptions.mix[run, i]) for i, component in enumerate(COMPONENT_ORDER)}
    return to_stored_score(overall_score(combine(parts, mix=mix)))


def spread(results: Float32Array) -> FloatArray:
    """격자별 반복 결과(반복 수, 격자 수)의 상위 10%와 하위 10%의 차이."""
    cells = results.shape[1]
    width = np.empty(cells, dtype=np.float64)
    for start in range(0, cells, _SPREAD_CHUNK_CELLS):
        stop = min(start + _SPREAD_CHUNK_CELLS, cells)
        block = results[:, start:stop].astype(np.float64)
        low, high = np.percentile(block, [SPREAD_LOW_PERCENT, SPREAD_HIGH_PERCENT], axis=0)
        width[start:stop] = high - low
    return width


def prediction_uncertainty(
    data: ScoringData,
    runs: int = UNCERTAINTY_RUNS,
    jobs: int = MAX_JOBS,
    progress: Callable[[int], None] | None = None,
) -> Float32Array:
    """격자마다 예측 불확실성(0–100 점수의 폭). `jobs`는 결과를 바꾸지 않는다."""
    assumptions = draw_assumptions(data.type_slices, data.site_count, runs)
    results = run_repeated(
        data, score_under, assumptions, runs, min(jobs, MAX_JOBS), progress=progress
    )
    return to_stored_score(spread(results))

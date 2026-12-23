"""예측 불확실성: 난수를 미리 뽑기, 작업 수와 무관한 결과, 상위 10%와 하위 10%의 차이."""

from pathlib import Path

import numpy as np
import pytest

from chigis.risk.errors import RiskComputationError
from chigis.risk.levels import to_stored_score
from chigis.risk.parallel import run_repeated
from chigis.risk.score import combine, overall_score, type_parts
from chigis.risk.uncertainty import (
    Assumptions,
    draw_assumptions,
    prediction_uncertainty,
    score_under,
    spread,
)
from tests.risk import synthetic as syn

COUNTS = {"tomb": 24, "buddhist": 21, "fortress": 4, "living": 22}


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> syn.World:
    folder: Path = tmp_path_factory.mktemp("uncertainty")
    return syn.make_world(folder, COUNTS, width=40, height=30)


def test_assumptions_are_drawn_within_their_ranges(world: syn.World) -> None:
    drawn = draw_assumptions(world.data.type_slices, world.data.site_count, runs=300)

    assert drawn.runs == 300
    assert drawn.mix.shape == (300, 3)
    assert drawn.mix.sum(axis=1) == pytest.approx(np.ones(300))
    assert drawn.decay_m.min() >= 1000
    assert drawn.decay_m.max() <= 4000
    assert drawn.alpha.min() >= 2
    assert drawn.alpha.max() <= 10
    # 유형마다 복원 추출이라 뽑힌 횟수의 합이 유산 수와 같고, 일부는 0, 일부는 2 이상이다.
    for span in world.data.type_slices.values():
        counts = drawn.multiplicity[:, span]
        assert set(counts.sum(axis=1).tolist()) == {span.stop - span.start}
    assert drawn.multiplicity.min() == 0
    assert drawn.multiplicity.max() >= 2


def test_the_same_seed_draws_the_same_assumptions(world: syn.World) -> None:
    first = draw_assumptions(world.data.type_slices, world.data.site_count, runs=20)
    second = draw_assumptions(world.data.type_slices, world.data.site_count, runs=20)
    other = draw_assumptions(world.data.type_slices, world.data.site_count, runs=20, seed=1)

    for name in ("mix", "decay_m", "alpha", "multiplicity"):
        assert np.array_equal(getattr(first, name), getattr(second, name))
    assert not np.array_equal(first.mix, other.mix)


def test_neutral_assumptions_reproduce_the_risk_score(world: syn.World) -> None:
    sites = world.data.site_count
    neutral = Assumptions(
        mix=np.ones((1, 3)),
        decay_m=np.array([2000.0]),
        alpha=np.array([5.0]),
        multiplicity=np.ones((1, sites), dtype=np.int16),
    )

    baseline = to_stored_score(overall_score(combine(type_parts(world.data, np.ones(sites)))))

    assert np.array_equal(score_under(world.data, neutral, 0), baseline)


def test_spread_is_the_distance_between_the_10th_and_90th_percentiles() -> None:
    # 반복 11번, 격자 3개: 첫 격자는 0..10, 둘째는 모두 5, 셋째는 0..10의 두 배
    values = np.arange(11, dtype=np.float32)
    results = np.stack([values, np.full(11, 5.0, dtype=np.float32), 2 * values], axis=1)

    assert spread(results).tolist() == pytest.approx([8.0, 0.0, 16.0])


def test_one_worker_and_four_workers_give_identical_results(world: syn.World) -> None:
    drawn = draw_assumptions(world.data.type_slices, world.data.site_count, runs=12)

    single = run_repeated(world.data, score_under, drawn, 12, jobs=1, block_size=3)
    seen: list[int] = []
    four = run_repeated(
        world.data, score_under, drawn, 12, jobs=4, block_size=3, progress=seen.append
    )

    assert single.dtype == np.float32
    assert single.shape == (12, world.data.cell_count)
    assert np.array_equal(single, four)
    assert seen == [3, 6, 9, 12]


def test_prediction_uncertainty_does_not_depend_on_jobs_and_is_not_the_score(
    world: syn.World,
) -> None:
    single = prediction_uncertainty(world.data, runs=30, jobs=1)
    parallel = prediction_uncertainty(world.data, runs=30, jobs=4)
    risk = to_stored_score(
        overall_score(combine(type_parts(world.data, np.ones(world.data.site_count))))
    )

    assert np.array_equal(single, parallel)
    assert single.dtype == np.float32
    assert single.min() >= 0
    assert single.max() <= 100
    assert single.max() > 0
    assert not np.array_equal(single, risk)


def test_zero_runs_is_an_error(world: syn.World) -> None:
    with pytest.raises(RiskComputationError, match="1 이상"):
        prediction_uncertainty(world.data, runs=0, jobs=1)

"""확인 지점 판정: 블록 단위 복원 추출의 90% 범위가 모두 0보다 작을 때만 나아졌다고 한다."""

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.georef import corners
from chigis.georef.summits import Summit
from chigis.georef.verify import (
    Compared,
    block_labels,
    compare,
    interval,
    judge,
    measure,
    verify,
)
from tests.georef.support import make_sheet

FloatArray = NDArray[np.float64]


def compared(change: float, *, spread: float = 3.0, seed: int = 1) -> Compared:
    rng = np.random.default_rng(seed)
    labels = np.repeat(np.arange(12), 4)
    now = rng.uniform(30, 60, len(labels))
    trial = now + change + rng.normal(0, spread, len(labels))
    return compare(now, trial, labels)


def with_tail(now_tail: float, trial_tail: float) -> Compared:
    """같은 블록 둘: 17점은 20m → 5m, 3점은 `now_tail` → `trial_tail`. 90% 값은 3점의 값이다."""
    now = np.array(([20.0] * 17 + [now_tail] * 3) * 2)
    trial = np.array(([5.0] * 17 + [trial_tail] * 3) * 2)
    return compare(now, trial, np.repeat([0, 1], 20))


def test_a_clear_gain_is_judged_better() -> None:
    result = compared(-20.0)

    verdict = judge(result, result)

    assert result.change.high_m < 0
    assert verdict.better is True
    assert "지금보다 정확하다고 말할 수 있습니다" in verdict.statement
    assert f"{result.change.low_m:.1f}m에서 {result.change.high_m:.1f}m" in verdict.statement
    assert "확인 지점 48곳" in verdict.statement
    assert "정확도" not in verdict.statement
    assert verdict.note is None


def test_a_loss_is_not_better() -> None:
    result = compared(15.0)

    verdict = judge(result, result)

    assert result.change.low_m > 0
    assert verdict.better is False
    assert "지금보다 나아졌다고 말할 수 없습니다" in verdict.statement


def test_a_range_across_zero_is_not_better() -> None:
    result = compared(0.0, spread=25.0, seed=3)

    verdict = judge(result, result)

    assert result.change.low_m < 0 < result.change.high_m
    assert verdict.better is False


def test_the_same_points_give_the_same_range() -> None:
    change = np.random.default_rng(4).normal(-2, 30, 55)
    labels = np.repeat(np.arange(11), 5)

    assert interval(change, labels) == interval(change.copy(), labels.copy())


def test_blocks_are_drawn_whole_and_averaged_over_their_points() -> None:
    # 블록 0: 9점이 −10, 블록 1: 1점이 +100. 뽑힌 블록의 모든 점의 평균은 (−10·9 + 100) / 10 = 1.
    change = np.array([-10.0] * 9 + [100.0])
    labels = np.array([0] * 9 + [1])

    low, high = interval(change, labels)

    assert (low, high) == (-10.0, 100.0)
    result = compare(np.full(10, 50.0), 50.0 + change, labels)
    assert result.change.mean_m == pytest.approx(1.0)
    assert result.blocks == 2


def test_the_note_is_added_when_all_points_disagree_with_the_clear_ones() -> None:
    better, worse = compared(-20.0), compared(15.0)

    first = judge(better, worse)
    second = judge(worse, better)

    assert first.better is True
    assert first.note is not None
    assert "판정이 다릅니다" in first.note
    assert "나아졌다고 말할 수 없습니다" in first.note
    assert second.better is False
    assert second.note is not None
    assert "지금보다 정확하다고 말할 수 있습니다" in second.note


def test_blocks_are_counted_per_sheet() -> None:
    sheets = np.array([0, 0, 0, 1, 1])
    pixels = np.array([[10, 10], [1599, 1599], [1600, 10], [10, 10], [20, 20]], dtype=float)

    labels = block_labels(sheets, pixels, 1600)

    assert labels.tolist() == [0, 0, 1, 2, 2]


def test_the_summit_errors_are_distances_to_the_top() -> None:
    sheet = make_sheet("aa000aa0001", 2000, 2000)
    pixel = (700.0, 900.0)
    [[east, north]] = corners.to_ground(sheet, np.array([pixel])).tolist()
    summits = (
        Summit(sheet.sheet_id, pixel, 100.0, (round(east) + 30, round(north) - 40), True),
        Summit(sheet.sheet_id, pixel, 100.0, (round(east), round(north)), False),
    )

    step = np.array([30.0, -40.0])
    moved = {sheet.sheet_id: lambda p: corners.to_ground(sheet, p) + step}

    errors = measure((sheet,), summits, moved)

    assert errors.now_m == pytest.approx([50.0, 0.0], abs=1.0)
    assert errors.trial_m == pytest.approx([0.0, 50.0], abs=1.0)
    assert errors.old[0] == pytest.approx(corners.to_lonlat(sheet, np.array([pixel]))[0])
    assert errors.clear.tolist() == [True, False]
    verdict = verify(errors, 1600)
    assert verdict.clear.points == 1
    assert verdict.all.points == 2


TAIL_SENTENCE = (
    " 다만 오차의 90% 값은 {}m에서 {}m로 줄지 않아, "
    "지금 크게 어긋난 곳까지 나아졌다는 뜻은 아닙니다."
)


@pytest.mark.parametrize(
    ("trial_tail", "written"), [(130.0, "130.0"), (100.0, "100.0"), (99.96, "100.0")]
)
def test_a_gain_that_keeps_the_large_errors_says_so(trial_tail: float, written: str) -> None:
    result = with_tail(100.0, trial_tail)

    verdict = judge(result, result)

    assert verdict.better is True
    assert verdict.statement.endswith(
        "정확하다고 말할 수 있습니다." + TAIL_SENTENCE.format("100.0", written)
    )


@pytest.mark.parametrize("trial_tail", [90.0, 99.94])
def test_a_gain_that_also_cuts_the_large_errors_adds_nothing(trial_tail: float) -> None:
    result = with_tail(100.0, trial_tail)

    verdict = judge(result, result)

    assert verdict.better is True
    assert verdict.statement.endswith("정확하다고 말할 수 있습니다.")


def test_no_sentence_about_large_errors_without_a_gain() -> None:
    result = with_tail(100.0, 200.0)

    verdict = judge(result, result)

    assert result.trial.p90_m > result.now.p90_m
    assert verdict.better is False
    assert verdict.statement.endswith("나아졌다고 말할 수 없습니다.")


def test_the_large_errors_are_those_of_the_clear_points() -> None:
    kept, cut = with_tail(100.0, 130.0), with_tail(100.0, 90.0)

    first = judge(kept, cut)
    second = judge(cut, kept)

    assert first.statement.endswith(TAIL_SENTENCE.format("100.0", "130.0"))
    assert "90% 값" not in second.statement

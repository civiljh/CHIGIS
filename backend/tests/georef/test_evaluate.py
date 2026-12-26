"""블록 교차검증: 뺀 블록과 가까운 점은 맞출 때 쓰지 않고, 건너뛴 점은 모든 변환에서 같다."""

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.georef.evaluate import (
    CrossValidation,
    Stats,
    cross_validate,
    pooled_stats,
    sheet_stats,
    smallest_median,
    summarize,
)
from chigis.georef.settings import SETTINGS
from chigis.georef.transforms import FITTED, TRANSFORMS, TransformId

FloatArray = NDArray[np.float64]


def lattice(columns: int, rows: int) -> FloatArray:
    """자동 기준점처럼 400화소 간격인 격자(실제 도엽의 창 가운데 자리)."""
    x, y = np.meshgrid(np.arange(columns) * 400 + 883.5, np.arange(rows) * 400 + 883.5)
    return np.column_stack([x.ravel(), y.ravel()])


def current(p: FloatArray) -> FloatArray:
    return np.column_stack([1_150_000 + 3.2 * p[:, 0], 1_760_000 - 3.2 * p[:, 1]])


def warped(p: FloatArray) -> FloatArray:
    bend = np.column_stack([30 * np.sin(p[:, 0] / 2000), 20 * np.cos(p[:, 1] / 1500)])
    noise = np.random.default_rng(2).normal(0, 3, p.shape)
    return np.asarray(current(p) + bend + noise, dtype=np.float64)


def predictions(result: CrossValidation, target: FloatArray, kind: TransformId) -> FloatArray:
    return result.residuals[kind] + target


def test_the_held_out_block_and_its_neighbourhood_are_never_fitted() -> None:
    pixels = lattice(16, 13)
    target = warped(pixels)
    block = np.floor_divide(pixels, SETTINGS.block_px)
    held = np.all(block == (1, 1), axis=1)
    delta = pixels[:, None, :] - pixels[held][None, :, :]
    near = (np.hypot(delta[..., 0], delta[..., 1]) <= SETTINGS.exclusion_px).any(axis=1)
    # 딱 800화소 떨어진 점도 빼야 한다(400화소 격자에는 그런 점이 있다).
    assert (np.isclose(np.hypot(delta[..., 0], delta[..., 1]), 800).any(axis=1) & ~held).any()
    broken = target.copy()
    broken[near] += 1000.0

    good = cross_validate(pixels, current(pixels), target, SETTINGS)
    bad = cross_validate(pixels, current(pixels), broken, SETTINGS)

    assert good.evaluated[held].all()
    for kind in FITTED:
        assert np.allclose(
            predictions(good, target, kind)[held], predictions(bad, broken, kind)[held], atol=1e-6
        ), kind


def test_a_point_just_beyond_the_neighbourhood_is_fitted() -> None:
    pixels = lattice(16, 13)
    target = warped(pixels)
    held = np.all(np.floor_divide(pixels, SETTINGS.block_px) == (0, 0), axis=1)
    delta = pixels[:, None, :] - pixels[held][None, :, :]
    closest = np.hypot(delta[..., 0], delta[..., 1]).min(axis=1)
    beyond = int(np.flatnonzero((closest > SETTINGS.exclusion_px) & (closest < 900))[0])
    broken = target.copy()
    broken[beyond] += 1000.0

    good = cross_validate(pixels, current(pixels), target, SETTINGS)
    bad = cross_validate(pixels, current(pixels), broken, SETTINGS)

    change = predictions(good, target, "tps")[held] - predictions(bad, broken, "tps")[held]
    assert np.abs(change).max() > 1.0


def test_skipped_points_are_left_out_of_every_transform() -> None:
    # 작은 격자: 어떤 블록은 남는 점이 12곳보다 적어 건너뛴다.
    pixels = lattice(7, 5)

    result = cross_validate(pixels, current(pixels), warped(pixels), SETTINGS)

    assert 0 < int(result.evaluated.sum()) < len(pixels)
    for kind in TRANSFORMS:
        if kind not in result.failed:
            measured = ~np.isnan(result.residuals[kind][:, 0])
            assert np.array_equal(measured, result.evaluated), kind


def test_a_transform_that_cannot_be_fitted_on_a_block_has_no_numbers() -> None:
    pixels = lattice(8, 5)

    result = cross_validate(pixels, current(pixels), warped(pixels), SETTINGS)

    assert "poly3" in result.failed  # 남는 점이 20곳보다 적은 블록이 있다
    assert sheet_stats(result, "poly3") is None
    assert pooled_stats([result], "poly3") is None
    affine = sheet_stats(result, "affine")
    assert affine is not None
    assert affine.points == int(result.evaluated.sum())


def test_the_current_method_is_measured_on_the_same_points_without_fitting() -> None:
    pixels = lattice(10, 8)
    target = current(pixels) + np.array([30.0, -40.0])

    result = cross_validate(pixels, current(pixels), target, SETTINGS)

    stats = sheet_stats(result, "corners")
    assert stats == Stats(int(result.evaluated.sum()), 50.0, 50.0, 50.0)


def test_pooling_joins_the_points_of_all_sheets() -> None:
    first = cross_validate(*two(lattice(10, 8), 30.0), SETTINGS)
    second = cross_validate(*two(lattice(10, 8), 60.0), SETTINGS)

    pooled = pooled_stats([first, second], "corners")

    assert pooled is not None
    assert pooled.points == int(first.evaluated.sum() + second.evaluated.sum())
    assert pooled.median_m == pytest.approx(45.0)
    assert pooled.rmse_m == pytest.approx(np.sqrt((30.0**2 + 60.0**2) / 2))


def two(pixels: FloatArray, offset: float) -> tuple[FloatArray, FloatArray, FloatArray]:
    """(화소, 지금 방식, 맞춘 자리): 맞춘 자리는 지금 방식에서 동쪽으로 `offset`m."""
    return pixels, current(pixels), current(pixels) + np.array([offset, 0.0])


def test_no_points_give_no_numbers() -> None:
    empty = np.empty((0, 2))

    result = cross_validate(empty, empty, empty, SETTINGS)

    assert sheet_stats(result, "corners") is None
    assert summarize(empty) is None


def test_the_smallest_median_wins_and_ties_go_to_the_first() -> None:
    stats: dict[TransformId, Stats | None] = {
        "corners": Stats(9, 40.0, 1.0, 1.0),
        "similarity": Stats(9, 20.0, 1.0, 1.0),
        "affine": Stats(9, 20.0, 1.0, 1.0),
        "poly3": None,
    }

    assert smallest_median(stats, TRANSFORMS) == "similarity"
    assert smallest_median(stats, ("corners", "poly3")) == "corners"
    assert smallest_median(stats, ("poly3",)) is None

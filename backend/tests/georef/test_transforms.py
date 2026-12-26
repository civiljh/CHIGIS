"""일곱 변환: 자기 모양으로 만든 점을 되찾고, 역변환이 돌아오며, 풀 수 없는 배치는 까닭을 준다."""

from collections.abc import Callable

import numpy as np
import pytest
from numpy.typing import NDArray

from chigis.georef.transforms import (
    FITTED,
    LOPSIDED,
    MIN_POINTS,
    ON_A_LINE,
    TOO_FEW,
    FitError,
    InverseError,
    TransformId,
    fit,
    invert,
)

FloatArray = NDArray[np.float64]
ORIGIN = np.array([1_150_000.0, 1_760_000.0])


def pixels(count: int, seed: int = 1) -> FloatArray:
    return np.random.default_rng(seed).uniform(900, 7300, (count, 2))


def base(p: FloatArray) -> FloatArray:
    """지금 방식과 비슷한 아핀 식: 화소 → m, y는 남쪽으로."""
    x, y = p[:, 0], p[:, 1]
    return ORIGIN + np.column_stack([3.2 * x + 0.02 * y, 0.01 * x - 3.15 * y])


def similar(p: FloatArray) -> FloatArray:
    factor = 3.2 * np.exp(1j * np.radians(1.5))
    moved = factor * (p[:, 0] - 1j * p[:, 1])
    return np.asarray(ORIGIN + np.column_stack([moved.real, moved.imag]), dtype=np.float64)


def sheared(p: FloatArray) -> FloatArray:
    x, y = p[:, 0], p[:, 1]
    return ORIGIN + np.column_stack([3.3 * x + 0.3 * y + 40, 0.2 * x - 3.0 * y - 70])


def projected(p: FloatArray) -> FloatArray:
    x, y = p[:, 0], p[:, 1]
    below = 1 + 4e-6 * x - 3e-6 * y
    return ORIGIN + np.column_stack([3.2 * x / below, -3.1 * y / below])


def bent(degree: int) -> Callable[[FloatArray], FloatArray]:
    def shape(p: FloatArray) -> FloatArray:
        x, y = p[:, 0] / 3000, p[:, 1] / 3000
        east = 20 * x * y - 15 * x**2 + (6 * x**3 - 4 * x * y**2 if degree == 3 else 0)
        north = 12 * y**2 + 9 * x * y + (5 * y**3 + 3 * x**2 * y if degree == 3 else 0)
        return base(p) + np.column_stack([east, north])

    return shape


SHAPES: dict[TransformId, Callable[[FloatArray], FloatArray]] = {
    "similarity": similar,
    "affine": sheared,
    "projective": projected,
    "poly2": bent(2),
    "poly3": bent(3),
    "tps": sheared,  # 휨이 없는 자료는 평활해도 그대로 되찾는다.
}


@pytest.mark.parametrize("kind", FITTED)
def test_each_transform_finds_its_own_shape(kind: TransformId) -> None:
    train, unseen = pixels(40), pixels(25, seed=2)

    mapping = fit(kind, train, SHAPES[kind](train))

    assert np.abs(mapping(unseen) - SHAPES[kind](unseen)).max() < 0.001


def test_the_thin_plate_spline_recovers_its_own_smoothed_shape() -> None:
    # 평활(λ=1)이 있는 박판 스플라인은 y = K·w + P·c + λ·w꼴의 자료에서 그 함수를 정확히 되찾는다.
    train, unseen = pixels(30), pixels(20, seed=5)
    middle = train.mean(axis=0)
    a = (train - middle) / 3000
    design = np.column_stack([np.ones(len(a)), a])
    rng = np.random.default_rng(8)
    weights = rng.normal(0, 6, (len(a), 2))
    weights -= design @ np.linalg.lstsq(design, weights, rcond=None)[0]
    constants = np.array([[500.0, 800.0], [900.0, 40.0], [-30.0, -950.0]])

    def kernel(points: FloatArray) -> FloatArray:
        distance = np.linalg.norm(points[:, None, :] - a[None, :, :], axis=2)
        return np.asarray(np.where(distance > 0, distance**2 * np.log(distance + 1e-300), 0.0))

    def shape(points: FloatArray) -> FloatArray:
        linear = np.column_stack([np.ones(len(points)), points]) @ constants
        return np.asarray(ORIGIN + linear + kernel(points) @ weights)

    targets = shape(a) + 1.0 * weights

    mapping = fit("tps", train, targets)

    assert np.abs(kernel(a) @ weights).max() > 5  # 직선이 아닌 모양이다
    assert np.abs(mapping(unseen) - shape((unseen - middle) / 3000)).max() < 0.001


@pytest.mark.parametrize("kind", FITTED)
def test_the_inverse_returns_to_the_pixel(kind: TransformId) -> None:
    train, wanted = pixels(60), pixels(30, seed=4)
    noise = np.random.default_rng(9).normal(0, 2, train.shape)
    mapping = fit(kind, train, SHAPES[kind](train) + noise)
    linear = np.array([[3.2, 0.02], [0.01, -3.15]])
    start = wanted + np.random.default_rng(10).uniform(-60, 60, wanted.shape)

    found = invert(mapping, mapping(wanted), start, linear)

    assert np.abs(found - wanted).max() < 0.01


def test_a_mapping_that_cannot_be_inverted_is_an_error() -> None:
    linear = np.array([[3.2, 0.02], [0.01, -3.15]])
    points = pixels(5)

    with pytest.raises(InverseError):
        invert(lambda p: -base(p), base(points), points, linear)


@pytest.mark.parametrize("kind", FITTED)
def test_too_few_points_are_not_solved(kind: TransformId) -> None:
    train = pixels(MIN_POINTS[kind] - 1)

    with pytest.raises(FitError) as caught:
        fit(kind, train, base(train))

    assert str(caught.value) == TOO_FEW.format(need=MIN_POINTS[kind], have=MIN_POINTS[kind] - 1)


@pytest.mark.parametrize("kind", FITTED)
def test_points_on_a_line_are_not_solved(kind: TransformId) -> None:
    along = np.linspace(1000, 7000, 30)
    # 조금 휜 직선(지금 방식으로 놓으면 곧은 선도 화소에서는 몇 화소 휜다).
    line = np.column_stack([along, 500 + 0.7 * along + 4 * np.sin(along / 900)])

    with pytest.raises(FitError, match=ON_A_LINE):
        fit(kind, line, base(line))


def test_identical_points_are_not_solved() -> None:
    same = np.tile(np.array([[3000.0, 3000.0]]), (20, 1))

    with pytest.raises(FitError, match=ON_A_LINE):
        fit("similarity", same, base(same))


def test_two_rows_are_enough_for_the_affine_but_not_for_the_curves() -> None:
    xs = np.arange(12) * 400 + 883.5
    rows = np.concatenate([np.column_stack([xs, np.full(12, y)]) for y in (883.5, 1283.5)])

    assert np.abs(fit("affine", rows, sheared(rows))(rows) - sheared(rows)).max() < 0.001
    for kind in ("poly2", "poly3"):
        with pytest.raises(FitError, match=LOPSIDED):
            fit(kind, rows, sheared(rows))
